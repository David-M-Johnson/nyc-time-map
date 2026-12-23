// Upload overview textures only when their dated pixels change. Composite the whole pass before
// applying the atlas's existing geographic clip. During context loss or on
// software-only devices the caller uses the same source canvases directly.
export type Sprite = {
  canvas: HTMLCanvasElement
  left: number
  top: number
  alpha: number
  version: number
}
function create(gl: WebGL2RenderingContext) {
  const program = gl.createProgram()!
  function attach(type: number, source: string) {
    const shader = gl.createShader(type)!
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
    gl.deleteShader(shader)
  }
  attach(
    gl.VERTEX_SHADER,
    `#version 300 es
    uniform mat3 camera;
    uniform vec4 box;
    out vec2 uv;
    void main(){
      uv=vec2(gl_VertexID & 1,gl_VertexID >> 1);
      vec3 p=camera*vec3(box.xy+uv*box.zw,1.);
      gl_Position=vec4(p.xy,0.,1.);
    }`,
  )
  attach(
    gl.FRAGMENT_SHADER,
    `#version 300 es
    precision highp float;
    uniform sampler2D tile;
    uniform float opacity;
    in vec2 uv;
    out vec4 pixel;
    void main(){pixel=texture(tile,uv)*opacity;}`,
  )
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error('Unavailable compositor')
  gl.useProgram(program)
  gl.enable(gl.BLEND)
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true)
  const loc = (name: string) => gl.getUniformLocation(program, name)
  const camera = loc('camera'),
    box = loc('box'),
    opacity = loc('opacity')
  const textures = new WeakMap<HTMLCanvasElement, { texture: WebGLTexture; version: number }>()
  return (c: CanvasRenderingContext2D, sprites: Sprite[]) => {
    if (gl.isContextLost()) return false
    const { width: w, height: h } = c.canvas
    if (gl.canvas.width !== w || gl.canvas.height !== h) {
      gl.canvas.width = w
      gl.canvas.height = h
    }
    if (gl.drawingBufferWidth !== w || gl.drawingBufferHeight !== h) return false
    gl.viewport(0, 0, w, h)
    gl.clear(gl.COLOR_BUFFER_BIT)
    const m = c.getTransform()
    gl.uniformMatrix3fv(camera, false, [
      (2 * m.a) / w,
      (-2 * m.b) / h,
      0,
      (2 * m.c) / w,
      (-2 * m.d) / h,
      0,
      (2 * m.e) / w - 1,
      1 - (2 * m.f) / h,
      1,
    ])
    for (const { canvas, left, top, alpha, version } of sprites) {
      const cached = textures.get(canvas)
      if (!cached) {
        const texture = gl.createTexture()!
        gl.bindTexture(gl.TEXTURE_2D, texture)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, canvas)
        if (gl.getError() !== gl.NO_ERROR) return false
        textures.set(canvas, { texture, version })
      } else {
        gl.bindTexture(gl.TEXTURE_2D, cached.texture)
        if (cached.version !== version) {
          gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, canvas)
          cached.version = version
        }
      }
      gl.uniform4f(box, left, top, canvas.width * 8, canvas.height * 8)
      gl.uniform1f(opacity, alpha)
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    }
    if (gl.isContextLost()) return false
    c.save()
    c.resetTransform()
    c.globalAlpha = 1
    c.drawImage(gl.canvas, 0, 0)
    c.restore()
    return true
  }
}
let render: ReturnType<typeof create> | undefined
let attempted = false
export function composite(c: CanvasRenderingContext2D, sprites: Sprite[], moving: boolean) {
  if (moving && sprites.length > 20 && c.canvas.width * c.canvas.height < 9e6) {
    try {
      if (!attempted) {
        attempted = true
        const gl = document.createElement('canvas').getContext('webgl2', {
          failIfMajorPerformanceCaveat: true,
          depth: false,
          antialias: false,
        })
        if (gl) render = create(gl)
      }
      if (render?.(c, sprites)) return true
    } catch {
      render = undefined
    }
  }
  for (const { canvas, left, top, alpha, version } of sprites) {
    c.globalAlpha = alpha
    c.drawImage(canvas, left, top, canvas.width * 8, canvas.height * 8)
  }
  return false
}
