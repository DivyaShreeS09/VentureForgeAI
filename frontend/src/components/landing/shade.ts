const CORNERS = new Float32Array([-1, -1, 3, -1, -1, 3]);

/** Prepares a canvas to be filled by a fragment shader and gives the function that draws one
 * picture, or undefined where the browser has no WebGL: the page then keeps its plain sky.
 * Compiling can take seconds the first time, so it is left to the graphics process and asked after
 * between frames; asking for the result any earlier would freeze the page. */
export async function shade(canvas: HTMLCanvasElement, fragment: string): Promise<((time: number, dark: boolean) => void) | undefined> {
  const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
  if (!gl) return undefined;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, "attribute vec2 at; void main() { gl_Position = vec4(at, 0, 1); }"], [gl.FRAGMENT_SHADER, fragment]] as const) {
    const shader = gl.createShader(type);
    if (!shader) return undefined;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  const parallel = gl.getExtension("KHR_parallel_shader_compile");
  while (parallel && !gl.isContextLost() && !gl.getProgramParameter(program, parallel.COMPLETION_STATUS_KHR)) await new Promise((next) => setTimeout(next, 30));
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    if (import.meta.env.DEV) for (const shader of gl.getAttachedShaders(program) ?? []) console.warn(gl.getShaderInfoLog(shader));
    return undefined;
  }
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, CORNERS, gl.STATIC_DRAW);
  const at = gl.getAttribLocation(program, "at");
  gl.enableVertexAttribArray(at);
  gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
  const [size, time, light] = ["uSize", "uTime", "uLight"].map((name) => gl.getUniformLocation(program, name));
  return (seconds, dark) => {
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(size, canvas.width, canvas.height);
    gl.uniform1f(time, seconds);
    gl.uniform1f(light, dark ? 0 : 1);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}
