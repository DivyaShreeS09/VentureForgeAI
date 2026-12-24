/** The landing page's scenery, drawn by the graphics card. `uLight` is 0 for Obsidian Gold and 1 for
 * Celestial Platinum. Each picture is transparent where it has nothing to show, so scenes lie over
 * one another without a seam. */
const COMMON = `
precision highp float;
uniform vec2 uSize;
uniform float uTime;
uniform float uLight;

float hash(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
  float sum = 0.0, size = 0.5;
  for (int i = 0; i < 6; i++) {
    sum += size * noise(p);
    p = mat2(1.6, 1.2, -1.2, 1.6) * p + 3.1;
    size *= 0.5;
  }
  return sum;
}
mat2 turn(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

/* A world seen from space: a dark body, a lit limb and its air. Premultiplied. */
vec4 world(vec2 p, vec2 centre, float radius, vec2 sun, vec3 body, vec3 air) {
  vec2 q = p - centre;
  float d = length(q);
  float facing = smoothstep(-0.25, 1.0, dot(q / max(d, 0.0001), sun));
  float inside = smoothstep(radius + 0.0015, radius - 0.0015, d);
  float depth = sqrt(max(0.0, 1.0 - d * d / (radius * radius)));
  float cloud = fbm(q * 5.0 / radius + fbm(q * 9.0 / radius) * 1.4);
  vec3 ground = body * (0.55 + 0.9 * cloud) * (0.25 + 1.1 * facing);
  float limb = pow(1.0 - depth, 3.2) * facing;
  vec3 colour = mix(ground, air, clamp(limb * 1.15, 0.0, 1.0)) * inside;
  float halo = (1.0 - inside) * exp(-max(d - radius, 0.0) * 26.0 / radius * 0.45) * facing * facing;
  vec4 seen = vec4(colour + air * halo * 0.6, inside + halo * mix(0.15, 0.6, uLight));
  /* By day the side away from the sun melts into the sky. */
  return seen * mix(1.0, smoothstep(-0.75, 0.75, dot(q / radius, sun)), uLight);
}
`;

/** Clouds of dust behind the whole page, kept low where the words are. */
export const NEBULA = `${COMMON}
void main() {
  vec2 uv = gl_FragCoord.xy / uSize;
  vec2 p = uv * vec2(uSize.x / uSize.y, 1.0) * 3.4 + 2.6;
  vec2 warp = vec2(fbm(p + 1.7), fbm(p + 9.2));
  float dust = fbm(p + warp * 1.9);
  float wisp = fbm(p * 2.3 + warp * 2.6 + 4.0);
  float cloud = smoothstep(0.42, 0.86, dust) * (0.35 + 1.1 * smoothstep(0.35, 0.8, wisp));
  float hue = fbm(p * 0.55 + 20.0);
  float side = mix(0.3, 1.0, smoothstep(0.08, 0.46, abs(uv.x - 0.5)));
  if (uLight < 0.5) {
    vec3 blue = vec3(0.07, 0.19, 0.38), rose = vec3(0.30, 0.10, 0.17), ember = vec3(0.58, 0.29, 0.08);
    vec3 colour = mix(blue, rose, smoothstep(0.44, 0.54, hue));
    colour = mix(colour, ember, smoothstep(0.56, 0.70, hue));
    colour = (colour * cloud * 1.05 + ember * pow(cloud, 3.0) * 0.35) * side;
    gl_FragColor = vec4(colour, 0.0);
  } else {
    vec3 lilac = vec3(0.80, 0.79, 0.91), haze = vec3(0.80, 0.85, 0.93), gold = vec3(0.96, 0.89, 0.76);
    vec3 colour = mix(haze, lilac, smoothstep(0.38, 0.55, hue));
    colour = mix(colour, gold, smoothstep(0.56, 0.7, hue));
    colour = mix(colour, vec3(1.0), smoothstep(0.5, 0.75, wisp) * 0.75);
    float a = smoothstep(0.32, 0.8, dust) * 0.9 * mix(0.55, 1.0, side);
    gl_FragColor = vec4(colour * a, a);
  }
}`;

/** The hero: a world inside a ring of light, over still water. Held in a 16:10 frame whose edges
 * fade out. */
export const ORBIT = `${COMMON}
const float SHORE = -0.29;

vec4 over(vec4 top, vec4 under) { return top + under * (1.0 - top.a); }

/* One tilted ring made of fine strands that stream around it. */
vec4 ring(vec2 p, float tilt, float squash, float radius, float width, float speed, vec3 deep, vec3 bright, float hot) {
  vec2 q = turn(tilt) * p;
  q.y /= squash;
  float r = length(q);
  float off = (r - radius) / width;
  if (abs(off) > 3.2) return vec4(0.0);
  vec2 way = q / max(r, 0.0001);
  vec2 flow = turn(uTime * speed) * way;
  float strands = noise(vec2(r * 120.0 + flow.x * 5.0, flow.y * 3.0)) * 0.6 + noise(vec2(r * 300.0 - flow.y * 9.0, flow.x * 5.0)) * 0.5;
  strands = pow(strands, 2.4) * 2.2;
  float veil = fbm(flow * 2.2 + r * 5.0);
  float band = exp(-off * off * 0.9);
  float edge = exp(-pow((r - radius - width * 0.75) * 95.0, 2.0)) * 1.5;
  float side = 0.28 + 0.95 * pow(0.5 + 0.5 * dot(way, vec2(cos(hot), sin(hot))), 2.0) + 0.65 * pow(0.5 - 0.5 * dot(way, vec2(cos(hot), sin(hot))), 4.0);
  float bloom = exp(-abs(off) * 1.5) * 0.09;
  float light = (band * strands * (0.35 + veil) + edge * (0.4 + veil) + bloom) * side;
  vec3 colour = mix(deep, bright, clamp(light * 0.85, 0.0, 1.0));
  return vec4(colour * light, light);
}

/* The themes share one set of calls: a branch each would double what the browser has to compile. */
vec4 sky(vec2 p) {
  vec2 hub = p - vec2(0.17, 0.07);
  vec4 body = world(p, vec2(0.27, -0.05), mix(0.43, 0.40, uLight), normalize(vec2(-0.62, 0.8)), mix(vec3(0.012, 0.035, 0.07), vec3(0.70, 0.71, 0.80), uLight), mix(vec3(0.16, 0.62, 0.95), vec3(1.0, 0.99, 0.97), uLight));
  vec4 inner = ring(hub, 0.40, 0.51, 0.38, 0.08, 0.10, mix(vec3(0.02, 0.22, 0.42), vec3(0.62, 0.63, 0.76), uLight), mix(vec3(0.45, 0.88, 1.0), vec3(1.0), uLight), 2.6);
  vec4 gold = ring(hub, 0.34, 0.375, 0.57, 0.055, 0.07, mix(vec3(0.72, 0.30, 0.03), vec3(0.80, 0.56, 0.20), uLight), mix(vec3(1.0, 0.84, 0.48), vec3(1.0, 0.95, 0.82), uLight), 3.5);
  vec4 fine = ring(hub, 0.50, 0.30, 0.60, 0.016, -0.05, mix(vec3(0.8, 0.42, 0.08), vec3(0.76, 0.52, 0.18), uLight), mix(vec3(1.0, 0.9, 0.64), vec3(1.0, 0.92, 0.74), uLight), 0.2);
  vec4 night = body;
  night.rgb += inner.rgb * 0.62 + gold.rgb * 1.15 + fine.rgb * 0.55 + vec3(0.02, 0.10, 0.19) * exp(-dot(hub, hub) * 7.0);
  vec4 day = over(clamp(inner, 0.0, 1.0) * 0.8, body * 0.62);
  day = over(clamp(fine, 0.0, 1.0) * 0.8, over(clamp(gold, 0.0, 1.0), day));
  vec4 sum = mix(night, day, uLight);
  /* Sparks thrown off the ring. */
  vec2 cell = p * 46.0 + vec2(uTime * 0.05, -uTime * 0.08);
  float seed = hash(floor(cell));
  float spark = smoothstep(0.16, 0.0, length(fract(cell) - 0.5 - 0.3 * vec2(seed - 0.5, fract(seed * 7.0) - 0.5))) * step(0.955, seed);
  vec2 q = turn(0.36) * hub; q.y /= 0.42;
  spark *= exp(-abs(length(q) - 0.56) * 9.0) * (0.55 + 0.45 * sin(uTime * 0.9 + seed * 60.0));
  vec3 tint = mix(vec3(1.0, 0.78, 0.42), vec3(0.86, 0.62, 0.24), uLight);
  sum += vec4(tint * spark, spark * uLight);
  return sum;
}

void main() {
  vec2 uv = gl_FragCoord.xy / uSize;
  vec2 p = (uv - 0.5) * vec2(1.6, 1.0);
  float below = SHORE - p.y;
  float water = step(0.0, below);
  float ripple = (noise(vec2(p.x * 9.0, below * 150.0 - uTime * 0.5)) - 0.5) * (0.012 + below * 0.22);
  vec4 colour = sky(mix(p, vec2(p.x + ripple, SHORE + below * 1.15 + ripple * 0.4), water));
  colour *= mix(1.0, (0.62 - below * 1.7) * (0.55 + 0.7 * noise(vec2(p.x * 5.0, below * 210.0 - uTime * 0.35))), water);
  float glint = exp(-abs(below) * 130.0) * exp(-pow((p.x - 0.12) * 1.75, 2.0)) * (0.65 + 0.35 * noise(vec2(p.x * 30.0, uTime * 0.6)));
  float hot = exp(-pow((p.x + 0.33) * 9.0, 2.0)) + 0.7 * exp(-pow((p.x - 0.52) * 11.0, 2.0));
  float path = water * hot * exp(-below * 9.0) * pow(noise(vec2(p.x * 26.0, below * 190.0 - uTime * 0.8)), 2.0) * 1.5;
  vec3 tint = mix(vec3(1.0, 0.68, 0.30), vec3(1.0, 0.93, 0.80), uLight);
  float shine = glint * (0.55 + hot) + path;
  colour += vec4(tint * shine, min(shine, 1.0) * uLight * 0.9);
  float mask = smoothstep(0.0, 0.16, uv.x) * smoothstep(1.0, 0.93, uv.x) * smoothstep(0.0, 0.14, uv.y) * smoothstep(1.0, 0.9, uv.y);
  gl_FragColor = clamp(colour, 0.0, 1.0) * mask;
}`;

/** The end of the journey: mountains under two worlds, lit by the emblem that stands on them.
 * `uv.x` 0.24 is where the emblem is. */
export const RIDGE = `${COMMON}
float height(vec2 p) {
  float sum = 0.0, size = 0.62, sharp = 1.0;
  vec2 q = p * 0.36;
  for (int i = 0; i < 8; i++) {
    float n = 1.0 - abs(noise(q) * 2.0 - 1.0);
    n *= n * sharp;
    sharp = clamp(n * 1.7, 0.0, 1.0);
    sum += n * size;
    q = mat2(1.6, 1.2, -1.2, 1.6) * q + 7.3;
    size *= 0.47;
  }
  return sum * 1.35;
}
void main() {
  vec2 uv = gl_FragCoord.xy / uSize;
  float aspect = uSize.x / uSize.y;
  vec2 p = vec2((uv.x - 0.5) * aspect, uv.y - 0.5);
  vec4 sum = vec4(0.0);
  vec3 airA = mix(vec3(0.20, 0.52, 0.85), vec3(1.0), uLight), airB = mix(vec3(0.24, 0.58, 0.92), vec3(1.0, 0.98, 0.95), uLight);
  vec3 body = mix(vec3(0.012, 0.028, 0.055), vec3(0.74, 0.75, 0.84), uLight);
  float fit = min(1.0, 0.25 + aspect * 0.45);
  vec4 a = world(p, vec2(-0.47 * aspect, -0.10), 0.44 * fit, normalize(vec2(0.45, 0.9)), body, airA);
  vec4 b = world(p, vec2(0.50 * aspect, -0.16), 0.27 * fit, normalize(vec2(-0.6, 0.8)), body, airB);
  sum = a * mix(1.0, 0.55, uLight);
  sum = b * mix(1.0, 0.55, uLight) + sum * (1.0 - b.a * mix(1.0, 0.55, uLight));

  /* Light rising from behind the ridge. */
  float dawn = exp(-pow((uv.x - 0.24) * 3.6, 2.0)) * exp(-max(uv.y - 0.18, 0.0) * 6.5);
  float dusk = exp(-pow((uv.x - 0.72) * 3.0, 2.0)) * exp(-max(uv.y - 0.2, 0.0) * 8.0);
  vec3 warm = mix(vec3(0.55, 0.29, 0.10), vec3(1.0, 0.90, 0.70), uLight);
  vec4 glow = vec4(warm, uLight * 0.75) * (dawn * 0.55 + dusk * 0.38);
  sum = glow + sum * (1.0 - glow.a);

  /* The land. */
  vec3 eye = vec3(0.0, 2.05, 0.0);
  vec3 ray = normalize(vec3(p.x * 1.15, p.y + 0.15, 1.0));
  float t = 0.6, last = 0.0, hit = 0.0;
  for (int i = 0; i < 230; i++) {
    vec3 at = eye + ray * t;
    float gap = at.y - height(at.xz + 11.0) * smoothstep(0.3, 5.0, at.z);
    if (gap < 0.0006 * t) { hit = 1.0; break; }
    last = t;
    t += max(0.0035 * t, gap * 0.3);
    if (t > 26.0) break;
  }
  if (hit > 0.5) {
    for (int i = 0; i < 6; i++) {
      float mid = (last + t) * 0.5;
      vec3 at = eye + ray * mid;
      if (at.y < height(at.xz + 11.0) * smoothstep(0.3, 5.0, at.z)) t = mid; else last = mid;
    }
    vec3 at = eye + ray * t;
    float e = 0.0011 * t;
    vec2 g = at.xz + 11.0;
    float h = height(g);
    vec3 n = normalize(vec3(h - height(g + vec2(e, 0)), e, h - height(g + vec2(0, e))));
    vec3 lamp = vec3(-0.27 * aspect * 5.2, 2.2, 5.0);
    vec3 to = lamp - at;
    float near = 1.0 / (1.0 + dot(to, to) * 0.42);
    float rim = pow(1.0 - max(dot(n, -ray), 0.0), 3.0) * smoothstep(0.0, 0.5, n.y);
    float key = max(dot(n, normalize(to)), 0.0) * near;
    float back = pow(max(dot(n, normalize(vec3(0.25, 0.35, 0.9))), 0.0), 2.0);
    float cool = max(dot(n, normalize(vec3(0.75, 0.6, -0.1))), 0.0);
    float grain = 0.55 + 0.95 * fbm(g * 26.0);
    vec3 land;
    if (uLight < 0.5) {
      land = vec3(0.020, 0.020, 0.024) * grain;
      land += vec3(1.0, 0.54, 0.18) * (key * 1.5 + back * 0.05 + rim * (0.16 + near * 1.6)) * grain * 0.6;
      land += vec3(0.10, 0.22, 0.40) * cool * cool * 0.42 * grain;
    } else {
      float snow = smoothstep(0.35, 0.8, n.y);
      land = mix(vec3(0.62, 0.62, 0.70), vec3(0.93, 0.93, 0.97), snow) * (0.66 + 0.36 * cool) * (0.9 + 0.12 * grain);
      land += vec3(1.0, 0.80, 0.48) * (key * 0.28 + back * 0.1 + rim * 0.12);
    }
    vec3 mist = mix(vec3(0.040, 0.034, 0.042), vec3(0.93, 0.92, 0.96), uLight);
    land = mix(land, mist, 1.0 - exp(-t * t * mix(0.0095, 0.0058, uLight)));
    sum = vec4(land, 1.0);
  }
  gl_FragColor = clamp(sum, 0.0, 1.0) * smoothstep(1.0, 0.72, uv.y);
}`;
