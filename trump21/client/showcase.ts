import * as T from 'three'
import { cards, type Card } from '../shared/cards.ts'

// Table coordinates in card widths. Z is the bottom of each piece.
type Piece = {
  art: 'back' | '4' | '7' | '11' | Card
  x: number
  y: number
  z: number
  angle: number
  pitch?: number
  tile?: boolean
}
const stock = 0.034
const pieces: Piece[] = [
  { art: 'back', x: -1.16, y: 0.18, z: 0, angle: 32 },
  { art: '4', x: -0.36, y: 0.92, z: stock * 0.8, angle: -16, pitch: -0.037 },
  { art: '11', x: 0.92, y: 0.32, z: 0, angle: -25 },
  { art: '7', x: -0.01, y: -0.48, z: stock * 1.42, angle: 11, pitch: 0.067 },
  { art: 'two_up', x: -1.52, y: 1.49, z: 0, angle: -17, tile: true },
  { art: 'swap_hidden', x: 0.71, y: 1.92, z: 0, angle: 22, tile: true },
  { art: 'shield_plus', x: 1.55, y: -0.74, z: 0, angle: -13, tile: true },
  { art: 'ultimate_draw', x: 0.78, y: -1.43, z: 0, angle: 17, tile: true },
  { art: 'exchange', x: -1.1, y: -1.1, z: 0, angle: -21, tile: true },
]
const tilt = T.MathUtils.degToRad(43)
const distance = 6.8
const tileSize = 0.56
const tileDepth = 0.113
const scaleFor = (w: number, h: number) => Math.min(w / 4.55, h / 3.58)
const label = (id: Piece['art']) => (id === 'back' ? '暗牌' : id in cards ? cards[id as Card][0] : id)
export const showcaseLabel = pieces.map((p) => label(p.art)).join('、')

function slab(w: number, h: number, r: number, depth: number, bevel: number) {
  const a = w / 2 - bevel,
    b = h / 2 - bevel
  const s = new T.Shape()
  s.moveTo(-a + r, -b)
  s.lineTo(a - r, -b)
  s.quadraticCurveTo(a, -b, a, -b + r)
  s.lineTo(a, b - r)
  s.quadraticCurveTo(a, b, a - r, b)
  s.lineTo(-a + r, b)
  s.quadraticCurveTo(-a, b, -a, b - r)
  s.lineTo(-a, -b + r)
  s.quadraticCurveTo(-a, -b, -a + r, -b)
  return new T.ExtrudeGeometry(s, {
    depth: depth - 2 * bevel,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 3,
    curveSegments: 6,
  }).translate(0, 0, bevel)
}

// The etched ring shares the table's vanishing point and receives the same shadows.
function dial() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 1536
  const ctx = canvas.getContext('2d')!
  ctx.translate(768, 768)
  ctx.strokeStyle = ctx.fillStyle = '#ffda8c'
  for (const [radius, line] of [
    [586, 1.5],
    [606, 3],
    [654, 2],
    [664, 1],
    [691, 2],
  ]) {
    ctx.beginPath()
    ctx.arc(0, 0, radius, 0, Math.PI * 2)
    ctx.lineWidth = line
    ctx.stroke()
  }
  for (let i = 0; i < 120; i++) {
    ctx.fillRect(-1.5, 614, 3, i % 5 ? 13 : 32)
    if (i % 15 === 0) {
      ctx.beginPath()
      ctx.moveTo(0, 736)
      ctx.lineTo(-13, 691)
      ctx.lineTo(0, 658)
      ctx.lineTo(13, 691)
      ctx.closePath()
      ctx.fill()
    }
    ctx.rotate(Math.PI / 60)
  }
  const map = new T.CanvasTexture(canvas)
  map.colorSpace = T.SRGBColorSpace
  map.anisotropy = 4
  const mesh = new T.Mesh(
    new T.PlaneGeometry(4.28, 4.28),
    new T.MeshBasicMaterial({ map, transparent: true, opacity: 0.52, depthWrite: false }),
  )
  mesh.position.y = 0.22
  mesh.renderOrder = -2
  return mesh
}

export class Showcase {
  private scene = new T.Scene()
  private camera = new T.PerspectiveCamera(30, 1, 0.1, 20)
  private faces = new Map<string, T.MeshStandardMaterial>()
  constructor() {
    this.camera.position.set(0, -distance * Math.sin(tilt), distance * Math.cos(tilt))
    this.camera.lookAt(0, 0, 0)
    const key = new T.DirectionalLight(0xfffbf5, 2.45)
    key.position.set(-3.2, 4, 5.5)
    key.castShadow = true
    // Only the face textures change. The opaque bodies cast a fixed shadow.
    key.shadow.autoUpdate = false
    key.shadow.needsUpdate = true
    Object.assign(key.shadow.camera, {
      left: -2.7,
      right: 2.7,
      top: 2.7,
      bottom: -2.7,
      near: 2,
      far: 13,
    })
    key.shadow.mapSize.set(1536, 1536)
    key.shadow.bias = -0.00018
    key.shadow.normalBias = 0.002
    key.shadow.radius = 5
    const rim = new T.DirectionalLight(0xffdb9e, 1.8)
    rim.position.set(5, -2, 1)
    const ground = new T.Mesh(
      new T.PlaneGeometry(8, 8),
      new T.ShadowMaterial({ opacity: 0.54, depthWrite: false }),
    )
    ground.receiveShadow = true
    ground.renderOrder = -1
    this.scene.add(dial(), ground, key, rim, new T.HemisphereLight(0xe6edff, 0x9d889d, 1.64))
    const paper = new T.MeshStandardMaterial({ color: 0xdbc39b, roughness: 0.76 })
    const brass = new T.MeshStandardMaterial({ color: 0xffc165, roughness: 0.3, metalness: 0.48 })
    const bronze = new T.MeshStandardMaterial({ color: 0x87522e, roughness: 0.46, metalness: 0.32 })
    const sheet = slab(1, 1.4, 0.05, stock, 0.005)
    const body = slab(tileSize - 0.012, tileSize - 0.012, 0.05, 0.069, 0.009)
    const band = slab(tileSize, tileSize, 0.045, 0.022, 0.006)
    const cardFace = new T.PlaneGeometry(1, 1.4)
    const tileFace = new T.PlaneGeometry(tileSize - 0.01, tileSize - 0.01)
    for (const piece of pieces) {
      const group = new T.Group()
      const layer = (geometry: T.BufferGeometry, material: T.Material, z: number) => {
        const mesh = new T.Mesh(geometry, material)
        mesh.position.z = z
        mesh.castShadow = geometry !== tileFace && geometry !== cardFace
        mesh.receiveShadow = true
        group.add(mesh)
      }
      if (piece.tile) {
        layer(band, brass, 0)
        layer(body, bronze, 0.022)
        layer(band, brass, tileDepth - 0.022)
      } else layer(sheet, paper, 0)
      const mat = new T.MeshStandardMaterial({ roughness: piece.tile ? 0.56 : 0.84, alphaTest: 0.5 })
      this.faces.set(piece.art, mat)
      layer(piece.tile ? tileFace : cardFace, mat, (piece.tile ? tileDepth : stock) + 0.0004)
      group.rotation.set(piece.pitch ?? 0, 0, T.MathUtils.degToRad(piece.angle), 'ZXY')
      group.position.set(piece.x, piece.y, piece.z)
      this.scene.add(group)
    }
  }
  draw(renderer: T.WebGLRenderer, w: number, h: number, texture: (id: string) => T.Texture) {
    for (const [id, mat] of this.faces) mat.map = texture(id)
    this.camera.aspect = w / h
    this.camera.fov = T.MathUtils.radToDeg(2 * Math.atan(h / (2 * distance * scaleFor(w, h))))
    this.camera.updateProjectionMatrix()
    renderer.render(this.scene, this.camera)
  }
}

// Keep the same composition on systems without a WebGL 2 context.
export function fallbackShowcase(el: HTMLElement, w: number, h: number, art: (id: string) => string) {
  const scale = scaleFor(w, h)
  const plane = document.createElement('div')
  plane.style.cssText = `position:absolute;left:50%;top:50%;transform-style:preserve-3d;transform:perspective(${distance * scale}px) rotateX(${tilt}rad)`
  for (const p of pieces) {
    const img = new Image()
    img.alt = label(p.art)
    img.src = art(p.art)
    const width = (p.tile ? tileSize : 1) * scale
    const depth = (p.tile ? tileDepth : stock) * scale
    img.style.cssText = `position:absolute;max-width:none;width:${width}px;border-radius:7%;box-shadow:0 ${depth * 0.65}px ${p.tile ? '#926134' : '#bea989'},4px ${depth + 6}px 12px #0009;transform:translate(-50%,-50%) translate3d(${p.x * scale}px,${-p.y * scale}px,${p.z * scale + depth}px) rotate(${-p.angle}deg)`
    plane.append(img)
  }
  el.replaceChildren(plane)
}
