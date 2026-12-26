#version 440
// A rounded rectangle filled between two colors, dithered so that dark, slow
// gradients do not band on an 8-bit surface.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float radius;
    float stop;
    float horizontal;
    vec2 size;
    vec4 from;
    vec4 to;
};

void main() {
    vec2 p = qt_TexCoord0 * size;
    float along = horizontal > 0.5 ? qt_TexCoord0.x : qt_TexCoord0.y;
    vec4 color = mix(from, to, clamp(along / stop, 0.0, 1.0));
    vec2 corner = abs(p - size * 0.5) - size * 0.5 + radius;
    float edge = length(max(corner, 0.0)) + min(max(corner.x, corner.y), 0.0) - radius;
    color *= clamp(0.5 - edge, 0.0, 1.0) * qt_Opacity;
    float noise = fract(52.9829189 * fract(dot(floor(gl_FragCoord.xy), vec2(0.06711056, 0.00583715))));
    fragColor = vec4(color.rgb + (noise - 0.5) / 255.0 * step(0.001, color.a), color.a);
}
