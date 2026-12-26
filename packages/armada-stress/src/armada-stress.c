// SPDX-License-Identifier: MIT
//
// Load test for overclock tuning that checks every result; see README.md.
// Exit status: 0 passed, 1 wrong result, 2 could not run, 3 GPU hung or lost.

#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <vulkan/vulkan.h>

#include "stress_spv.h"

enum { PASS = 0, MISMATCH = 1, UNAVAILABLE = 2, HUNG = 3 };

#define LANES 256u
#define GROUPS 1024u
#define INVOCATIONS (LANES * GROUPS)
#define ROUNDS 768u
#define INPUT_WORDS (1u << 22)
#define SEEDS 4u
// Workgroups replayed on the CPU for each seed; the rest are compared run to run.
#define CHECKED_GROUPS 8u
// One pass runs while the previous one is checked, so the GPU never idles.
#define SLOTS 2u
// The kernel resets the GPU when one submission runs for about a second, so a pass is split.
#define CHUNK_GROUPS 64u
#define CHUNKS (SEEDS * GROUPS / CHUNK_GROUPS)
#define FENCE_TIMEOUT_NS 8000000000ull

static double now_seconds(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static uint32_t mix32(uint32_t x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return x;
}

static const uint32_t seeds[SEEDS] = { 0x9e3779b9u, 0x85ebca6bu, 0xc2b2ae35u, 0x27d4eb2fu };

// Replays the shader's integer path for one workgroup.
static void replay_group(const uint32_t *input, uint32_t seed, uint32_t group, uint32_t *out)
{
    uint32_t h[LANES], next[LANES];
    for (uint32_t lane = 0; lane < LANES; lane++)
        h[lane] = mix32((group * LANES + lane) ^ seed);
    for (uint32_t r = 0; r < ROUNDS; r++) {
        for (uint32_t lane = 0; lane < LANES; lane++)
            h[lane] = mix32(h[lane] + input[(h[lane] ^ r) & (INPUT_WORDS - 1)]);
        for (uint32_t lane = 0; lane < LANES; lane++)
            next[lane] = h[lane] ^ h[(lane + 1u + (r & 31u)) & (LANES - 1)];
        memcpy(h, next, sizeof(h));
    }
    memcpy(out, h, sizeof(h));
}

struct result {
    bool ran;
    int status;
    uint64_t rounds;
    uint64_t errors;
    double rate;
    char reason[160];
};

static atomic_bool stop_requested;

// Stopping early still reports what was checked so far.
static void on_term(int sig)
{
    (void)sig;
    atomic_store(&stop_requested, true);
}

// ---------------------------------------------------------------- CPU

struct cpu_worker {
    pthread_t thread;
    int cpu;
    uint64_t gold;
    uint64_t passes;
    uint64_t errors;
};

static uint64_t cpu_chain(uint64_t seed)
{
    uint64_t a = seed, b = seed ^ 0x9e3779b97f4a7c15ull;
    double x = (double)(seed & 0xffff) / 65536.0 + 0.5, y = 0.75;
    for (int i = 0; i < 2000000; i++) {
        a ^= a << 13;
        a ^= a >> 7;
        a ^= a << 17;
        b = b * 6364136223846793005ull + a;
        x = x * 0.999999 + (double)(b >> 40) * 1e-9;
        y = y * 0.999998 + x * 1e-6;
    }
    union { double d; uint64_t u; } fx = { x }, fy = { y };
    return a ^ b ^ fx.u ^ (fy.u << 1);
}

static void *cpu_run(void *arg)
{
    struct cpu_worker *w = arg;
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(w->cpu, &set);
    sched_setaffinity(0, sizeof(set), &set);
    while (!atomic_load(&stop_requested)) {
#ifdef ARMADA_STRESS_FAULT_CPU
        if (w->cpu == 1 && w->passes == 2)
            w->gold ^= 1u;
#endif
        if (cpu_chain(0x1234567u) != w->gold)
            w->errors++;
        w->passes++;
    }
    return NULL;
}

static int parse_cpus(const char *list, int *cpus, int max)
{
    int count = 0;
    const char *p = list;
    while (*p && count < max) {
        char *end;
        long lo = strtol(p, &end, 10);
        if (end == p || lo < 0)
            return -1;
        long hi = lo;
        if (*end == '-') {
            p = end + 1;
            hi = strtol(p, &end, 10);
            if (end == p || hi < lo)
                return -1;
        }
        for (long c = lo; c <= hi && count < max; c++)
            cpus[count++] = (int)c;
        p = *end == ',' ? end + 1 : end;
        if (*end && *end != ',')
            return -1;
    }
    return count;
}

// ---------------------------------------------------------------- GPU

struct gpu {
    VkInstance instance;
    VkPhysicalDevice physical;
    VkDevice device;
    VkQueue queue;
    uint32_t queue_family;
    VkBuffer input, output[SLOTS];
    VkDeviceMemory input_memory, output_memory[SLOTS];
    uint32_t *input_map, *output_map[SLOTS];
    VkDescriptorSetLayout set_layout;
    VkDescriptorPool pool;
    VkDescriptorSet set[SLOTS];
    VkPipelineLayout layout;
    VkShaderModule shader;
    VkPipeline pipeline;
    VkCommandPool commands;
    VkCommandBuffer cmd[SLOTS][CHUNKS];
    VkFence fence[SLOTS];
    char name[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE];
};

static int find_memory(struct gpu *g, uint32_t bits, VkMemoryPropertyFlags want)
{
    VkPhysicalDeviceMemoryProperties props;
    vkGetPhysicalDeviceMemoryProperties(g->physical, &props);
    for (uint32_t i = 0; i < props.memoryTypeCount; i++)
        if ((bits & (1u << i)) && (props.memoryTypes[i].propertyFlags & want) == want)
            return (int)i;
    return -1;
}

static bool make_buffer(struct gpu *g, VkDeviceSize size, VkBuffer *buffer, VkDeviceMemory *memory, uint32_t **map)
{
    VkBufferCreateInfo info = {
        .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = size,
        .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
        .sharingMode = VK_SHARING_MODE_EXCLUSIVE,
    };
    if (vkCreateBuffer(g->device, &info, NULL, buffer) != VK_SUCCESS)
        return false;
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(g->device, *buffer, &req);
    VkMemoryPropertyFlags want = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    // Comparing results from uncached memory is slower than computing them.
    int type = find_memory(g, req.memoryTypeBits, want | VK_MEMORY_PROPERTY_HOST_CACHED_BIT);
    if (type < 0)
        type = find_memory(g, req.memoryTypeBits, want);
    if (type < 0)
        return false;
    VkMemoryAllocateInfo alloc = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = req.size,
        .memoryTypeIndex = (uint32_t)type,
    };
    if (vkAllocateMemory(g->device, &alloc, NULL, memory) != VK_SUCCESS)
        return false;
    if (vkBindBufferMemory(g->device, *buffer, *memory, 0) != VK_SUCCESS)
        return false;
    return vkMapMemory(g->device, *memory, 0, size, 0, (void **)map) == VK_SUCCESS;
}

static bool gpu_open(struct gpu *g, char *reason, size_t reason_size)
{
    VkApplicationInfo app = {
        .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "armada-stress",
        .apiVersion = VK_API_VERSION_1_1,
    };
    VkInstanceCreateInfo instance_info = {
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &app,
    };
    if (vkCreateInstance(&instance_info, NULL, &g->instance) != VK_SUCCESS) {
        snprintf(reason, reason_size, "no Vulkan driver");
        return false;
    }
    uint32_t count = 0;
    vkEnumeratePhysicalDevices(g->instance, &count, NULL);
    VkPhysicalDevice devices[8];
    if (count > 8)
        count = 8;
    vkEnumeratePhysicalDevices(g->instance, &count, devices);
    // A software renderer would test the CPU, not the GPU.
    bool allow_cpu = getenv("ARMADA_STRESS_ALLOW_CPU_DEVICE") != NULL;
    g->physical = VK_NULL_HANDLE;
    for (uint32_t i = 0; i < count; i++) {
        VkPhysicalDeviceProperties props;
        vkGetPhysicalDeviceProperties(devices[i], &props);
        if (props.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU && !allow_cpu)
            continue;
        g->physical = devices[i];
        snprintf(g->name, sizeof(g->name), "%s", props.deviceName);
        break;
    }
    if (g->physical == VK_NULL_HANDLE) {
        snprintf(reason, reason_size, "no Vulkan GPU");
        return false;
    }
    uint32_t families = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(g->physical, &families, NULL);
    VkQueueFamilyProperties family_props[16];
    if (families > 16)
        families = 16;
    vkGetPhysicalDeviceQueueFamilyProperties(g->physical, &families, family_props);
    g->queue_family = UINT32_MAX;
    for (uint32_t i = 0; i < families; i++)
        if (family_props[i].queueFlags & VK_QUEUE_COMPUTE_BIT) {
            g->queue_family = i;
            break;
        }
    if (g->queue_family == UINT32_MAX) {
        snprintf(reason, reason_size, "no compute queue");
        return false;
    }
    float priority = 1.0f;
    VkDeviceQueueCreateInfo queue_info = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = g->queue_family,
        .queueCount = 1,
        .pQueuePriorities = &priority,
    };
    VkDeviceCreateInfo device_info = {
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &queue_info,
    };
    if (vkCreateDevice(g->physical, &device_info, NULL, &g->device) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not open the GPU");
        return false;
    }
    vkGetDeviceQueue(g->device, g->queue_family, 0, &g->queue);

    VkDeviceSize output_size = (VkDeviceSize)SEEDS * INVOCATIONS * 2 * sizeof(uint32_t);
    if (!make_buffer(g, INPUT_WORDS * sizeof(uint32_t), &g->input, &g->input_memory, &g->input_map) ||
        !make_buffer(g, output_size, &g->output[0], &g->output_memory[0], &g->output_map[0]) ||
        !make_buffer(g, output_size, &g->output[1], &g->output_memory[1], &g->output_map[1])) {
        snprintf(reason, reason_size, "could not allocate GPU memory");
        return false;
    }
    uint32_t x = 0x2545f491u;
    for (uint32_t i = 0; i < INPUT_WORDS; i++) {
        x = mix32(x + i);
        g->input_map[i] = x;
    }

    VkDescriptorSetLayoutBinding bindings[2] = {
        { 0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL },
        { 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL },
    };
    VkDescriptorSetLayoutCreateInfo set_info = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 2,
        .pBindings = bindings,
    };
    VkPushConstantRange push = { VK_SHADER_STAGE_COMPUTE_BIT, 0, 4 * sizeof(uint32_t) };
    VkDescriptorPoolSize pool_size = { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 2 * SLOTS };
    VkDescriptorPoolCreateInfo pool_info = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = SLOTS,
        .poolSizeCount = 1,
        .pPoolSizes = &pool_size,
    };
    if (vkCreateDescriptorSetLayout(g->device, &set_info, NULL, &g->set_layout) != VK_SUCCESS ||
        vkCreateDescriptorPool(g->device, &pool_info, NULL, &g->pool) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not create descriptors");
        return false;
    }
    VkDescriptorSetLayout set_layouts[SLOTS] = { g->set_layout, g->set_layout };
    VkDescriptorSetAllocateInfo set_alloc = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = g->pool,
        .descriptorSetCount = SLOTS,
        .pSetLayouts = set_layouts,
    };
    if (vkAllocateDescriptorSets(g->device, &set_alloc, g->set) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not allocate descriptors");
        return false;
    }
    for (uint32_t slot = 0; slot < SLOTS; slot++) {
        VkDescriptorBufferInfo buffers[2] = {
            { g->input, 0, VK_WHOLE_SIZE },
            { g->output[slot], 0, VK_WHOLE_SIZE },
        };
        VkWriteDescriptorSet writes[2];
        for (int i = 0; i < 2; i++)
            writes[i] = (VkWriteDescriptorSet){
                .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                .dstSet = g->set[slot],
                .dstBinding = (uint32_t)i,
                .descriptorCount = 1,
                .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
                .pBufferInfo = &buffers[i],
            };
        vkUpdateDescriptorSets(g->device, 2, writes, 0, NULL);
    }

    VkPipelineLayoutCreateInfo layout_info = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1,
        .pSetLayouts = &g->set_layout,
        .pushConstantRangeCount = 1,
        .pPushConstantRanges = &push,
    };
    VkShaderModuleCreateInfo shader_info = {
        .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = sizeof(stress_spv),
        .pCode = stress_spv,
    };
    if (vkCreatePipelineLayout(g->device, &layout_info, NULL, &g->layout) != VK_SUCCESS ||
        vkCreateShaderModule(g->device, &shader_info, NULL, &g->shader) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not load the shader");
        return false;
    }
    VkComputePipelineCreateInfo pipeline_info = {
        .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .stage = {
            .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
            .stage = VK_SHADER_STAGE_COMPUTE_BIT,
            .module = g->shader,
            .pName = "main",
        },
        .layout = g->layout,
    };
    if (vkCreateComputePipelines(g->device, VK_NULL_HANDLE, 1, &pipeline_info, NULL, &g->pipeline) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not build the pipeline");
        return false;
    }

    VkCommandPoolCreateInfo pool_create = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex = g->queue_family,
    };
    VkCommandBufferAllocateInfo cmd_alloc = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY,
        .commandBufferCount = SLOTS * CHUNKS,
    };
    VkFenceCreateInfo fence_info = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    if (vkCreateCommandPool(g->device, &pool_create, NULL, &g->commands) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not create commands");
        return false;
    }
    cmd_alloc.commandPool = g->commands;
    if (vkAllocateCommandBuffers(g->device, &cmd_alloc, &g->cmd[0][0]) != VK_SUCCESS ||
        vkCreateFence(g->device, &fence_info, NULL, &g->fence[0]) != VK_SUCCESS ||
        vkCreateFence(g->device, &fence_info, NULL, &g->fence[1]) != VK_SUCCESS) {
        snprintf(reason, reason_size, "could not create commands");
        return false;
    }

    VkCommandBufferBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
    for (uint32_t slot = 0; slot < SLOTS; slot++) {
        for (uint32_t c = 0; c < CHUNKS; c++) {
            VkCommandBuffer cmd = g->cmd[slot][c];
            uint32_t params[4] = { seeds[c * CHUNK_GROUPS / GROUPS], ROUNDS, INPUT_WORDS - 1, c * CHUNK_GROUPS * LANES };
            vkBeginCommandBuffer(cmd, &begin);
            vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, g->pipeline);
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, g->layout, 0, 1, &g->set[slot], 0, NULL);
            vkCmdPushConstants(cmd, g->layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(params), params);
            vkCmdDispatch(cmd, CHUNK_GROUPS, 1, 1);
            vkEndCommandBuffer(cmd);
        }
    }
    return true;
}

static int gpu_submit(struct gpu *g, uint32_t slot)
{
    vkResetFences(g->device, 1, &g->fence[slot]);
    // Separate calls, so the driver cannot merge them into one submission.
    for (uint32_t c = 0; c < CHUNKS; c++) {
        VkSubmitInfo submit = {
            .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount = 1,
            .pCommandBuffers = &g->cmd[slot][c],
        };
        if (vkQueueSubmit(g->queue, 1, &submit, c == CHUNKS - 1 ? g->fence[slot] : VK_NULL_HANDLE) != VK_SUCCESS)
            return HUNG;
    }
    return PASS;
}

static int gpu_wait(struct gpu *g, uint32_t slot)
{
    return vkWaitForFences(g->device, 1, &g->fence[slot], VK_TRUE, FENCE_TIMEOUT_NS) == VK_SUCCESS ? PASS : HUNG;
}

static void gpu_run(double seconds, struct result *res)
{
    struct gpu g = { 0 };
    res->ran = true;
    if (!gpu_open(&g, res->reason, sizeof(res->reason))) {
        res->status = UNAVAILABLE;
        return;
    }
    size_t words = (size_t)SEEDS * INVOCATIONS * 2;
    uint32_t *gold = malloc(words * sizeof(uint32_t));
    uint32_t *lanes = malloc(LANES * sizeof(uint32_t));
    if (!gold || !lanes) {
        res->status = UNAVAILABLE;
        snprintf(res->reason, sizeof(res->reason), "out of memory");
        return;
    }
    if (gpu_submit(&g, 0) != PASS || gpu_wait(&g, 0) != PASS) {
        res->status = HUNG;
        snprintf(res->reason, sizeof(res->reason), "GPU did not finish the first pass");
        return;
    }
    memcpy(gold, g.output_map[0], words * sizeof(uint32_t));
#ifdef ARMADA_STRESS_FAULT_FIRST
    gold[(size_t)(509u % GROUPS) * LANES * 2] ^= 1u;
#endif
    // The first pass is the reference for every later one, so check it on the CPU first.
    for (uint32_t s = 0; s < SEEDS; s++) {
        for (uint32_t k = 0; k < CHECKED_GROUPS; k++) {
            uint32_t group = (k * 509u + s * 131u) % GROUPS;
            replay_group(g.input_map, seeds[s], s * GROUPS + group, lanes);
            for (uint32_t lane = 0; lane < LANES; lane++) {
                size_t at = ((size_t)(s * GROUPS + group) * LANES + lane) * 2;
                if (gold[at] != lanes[lane])
                    res->errors++;
            }
        }
    }
    res->rounds = 1;
    if (res->errors) {
        res->status = MISMATCH;
        snprintf(res->reason, sizeof(res->reason), "first pass disagrees with the CPU");
        return;
    }
    double end = now_seconds() + seconds;
    double first = 0;
    uint64_t timed = 0;
    bool queued[SLOTS] = { false };
    for (uint32_t slot = 0;; slot = (slot + 1) % SLOTS) {
        if (queued[slot]) {
            if (gpu_wait(&g, slot) != PASS) {
                res->status = HUNG;
                snprintf(res->reason, sizeof(res->reason), "GPU hung or was lost after %" PRIu64 " passes", res->rounds);
                return;
            }
            queued[slot] = false;
            res->rounds++;
            // Timed from one finished pass to the last, so starting up does not count.
            double done = now_seconds();
            if (!first)
                first = done;
            else
                res->rate = (double)++timed / (done - first);
            uint32_t *out = g.output_map[slot];
#ifdef ARMADA_STRESS_FAULT_LATER
            if (res->rounds == 3)
                out[words / 2] ^= 0x100u;
#endif
            if (memcmp(out, gold, words * sizeof(uint32_t)) != 0) {
                for (size_t i = 0; i < words; i++)
                    if (out[i] != gold[i])
                        res->errors++;
                res->status = MISMATCH;
                snprintf(res->reason, sizeof(res->reason), "pass %" PRIu64 " changed %" PRIu64 " results", res->rounds, res->errors);
                return;
            }
        }
        if (now_seconds() < end && !atomic_load(&stop_requested)) {
            memset(g.output_map[slot], 0, words * sizeof(uint32_t));
            if (gpu_submit(&g, slot) != PASS) {
                res->status = HUNG;
                snprintf(res->reason, sizeof(res->reason), "GPU was lost after %" PRIu64 " passes", res->rounds);
                return;
            }
            queued[slot] = true;
        } else if (!queued[(slot + 1) % SLOTS]) {
            break;
        }
    }
    snprintf(res->reason, sizeof(res->reason), "%.150s", g.name);
    res->status = PASS;
}

// ---------------------------------------------------------------- main

static void usage(void)
{
    fprintf(stderr, "usage: armada-stress gpu|cpu|both --seconds N [--cpus LIST]\n");
}

static void print_result(const char *key, const struct result *r, bool comma)
{
    const char *names[] = { "pass", "mismatch", "unavailable", "hung" };
    printf("\"%s\":{\"status\":\"%s\",\"passes\":%" PRIu64 ",\"errors\":%" PRIu64
           ",\"rate\":%.4f,\"detail\":\"",
           key, names[r->status], r->rounds, r->errors, r->rate);
    for (const char *c = r->reason; *c; c++)
        if (*c != '"' && *c != '\\' && (unsigned char)*c >= 0x20)
            putchar(*c);
    printf("\"}%s", comma ? "," : "");
}

struct gpu_job {
    double seconds;
    struct result res;
};

static void *gpu_thread(void *arg)
{
    struct gpu_job *job = arg;
    gpu_run(job->seconds, &job->res);
    return NULL;
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        usage();
        return UNAVAILABLE;
    }
    bool want_gpu = !strcmp(argv[1], "gpu") || !strcmp(argv[1], "both");
    bool want_cpu = !strcmp(argv[1], "cpu") || !strcmp(argv[1], "both");
    if (!want_gpu && !want_cpu) {
        usage();
        return UNAVAILABLE;
    }
    double seconds = 30;
    const char *cpu_list = NULL;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--seconds") && i + 1 < argc)
            seconds = atof(argv[++i]);
        else if (!strcmp(argv[i], "--cpus") && i + 1 < argc)
            cpu_list = argv[++i];
        else {
            usage();
            return UNAVAILABLE;
        }
    }
    if (seconds <= 0 || seconds > 3600) {
        usage();
        return UNAVAILABLE;
    }

    signal(SIGTERM, on_term);

    struct result cpu_res = { 0 };
    struct cpu_worker workers[64];
    int cpus[64];
    int ncpu = 0;
    double cpu_start = 0;
    if (want_cpu) {
        cpu_res.ran = true;
        if (cpu_list) {
            ncpu = parse_cpus(cpu_list, cpus, 64);
        } else {
            cpu_set_t set;
            sched_getaffinity(0, sizeof(set), &set);
            for (int c = 0; c < CPU_SETSIZE && ncpu < 64; c++)
                if (CPU_ISSET(c, &set))
                    cpus[ncpu++] = c;
        }
        if (ncpu <= 0) {
            fprintf(stderr, "armada-stress: bad --cpus\n");
            return UNAVAILABLE;
        }
        uint64_t gold = cpu_chain(0x1234567u);
        cpu_start = now_seconds();
        for (int i = 0; i < ncpu; i++) {
            workers[i] = (struct cpu_worker){ .cpu = cpus[i], .gold = gold };
            if (pthread_create(&workers[i].thread, NULL, cpu_run, &workers[i]) != 0) {
                fprintf(stderr, "armada-stress: %s\n", strerror(errno));
                return UNAVAILABLE;
            }
        }
    }

    struct gpu_job job = { .seconds = seconds };
    pthread_t gpu_tid;
    if (want_gpu)
        pthread_create(&gpu_tid, NULL, gpu_thread, &job);

    double end = now_seconds() + seconds;
    if (want_gpu) {
        pthread_join(gpu_tid, NULL);
        // A failed GPU test ends the run; a passed one already used up the time.
        if (job.res.status != PASS)
            end = now_seconds();
    }
    while (want_cpu && now_seconds() < end && !atomic_load(&stop_requested))
        usleep(100000);
    atomic_store(&stop_requested, true);
    for (int i = 0; want_cpu && i < ncpu; i++) {
        pthread_join(workers[i].thread, NULL);
        cpu_res.rounds += workers[i].passes;
        cpu_res.errors += workers[i].errors;
    }
    if (want_cpu) {
        cpu_res.rate = (double)cpu_res.rounds / (now_seconds() - cpu_start);
        cpu_res.status = cpu_res.errors ? MISMATCH : PASS;
        if (cpu_res.errors)
            snprintf(cpu_res.reason, sizeof(cpu_res.reason), "%" PRIu64 " wrong results", cpu_res.errors);
        else
            snprintf(cpu_res.reason, sizeof(cpu_res.reason), "%d CPUs", ncpu);
    }

    putchar('{');
    if (want_gpu)
        print_result("gpu", &job.res, want_cpu);
    if (want_cpu)
        print_result("cpu", &cpu_res, false);
    puts("}");

    int status = PASS;
    if (want_gpu)
        status = job.res.status;
    if (want_cpu && status == PASS)
        status = cpu_res.status;
    return status;
}
