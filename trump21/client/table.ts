import * as T from 'three'
import { Showcase, fallbackShowcase, showcaseLabel } from './showcase.ts'
import type { Game } from '../shared/game.ts'
import { seats } from '../shared/game.ts'

export type Theme = {
  name: string
  table: string
  shade: string
  panel: string
  accent: string
  folder: string
  faces: Record<string, string>
}
export const face = (t: Theme, id: string | number) =>
  t.faces[id] || '/themes/' + t.folder + '/' + id + '.svg'
type Pose = { x: number; y: number; w: number; z: number; angle: number; flip: number }
type Item = Pose & { key: string; art: string }
const card = (
  key: string,
  art: string,
  x: number,
  y: number,
  w: number,
  z: number,
  angle = 0,
  flip = 0,
): Item => ({ key, art, x, y, w, z, angle, flip })
function layout(g: Game, w: number, h: number): Item[] {
  const items: Item[] = []
  const size = Math.min(h * 0.221, w * 0.223, 236)
  // The two first cards share an anchor. Stable offsets never depend on the unseen value.
  const left = -w * 0.452 + size / 2
  for (const seat of seats) {
    const p = g[seat],
      top = seat === 'P2',
      row = [p.hidden, ...p.open]
    const step = Math.min(size * 1.105, (w * 0.904 - size) / Math.max(1, row.length - 1))
    row.forEach((n, i) => {
      const hidden = top && !i && !g.result
      const phase = g.round * 13 + (top ? 3 : 1) + i * 7
      const angle = (i % 2 === 0 ? 1 : -1) * (top ? 1 : -1) * (0.026 + 0.043 * Math.abs(Math.sin(phase)))
      items.push(
        card(
          seat + '-' + g.round + '-' + (i ? n : 'hidden'),
          hidden ? 'back' : String(n),
          left + i * step,
          (top ? 1 : -1) * h * 0.312 + Math.sin(phase * 1.31) * size * 0.025,
          size,
          5 + i * 6,
          angle,
          hidden ? Math.PI : 0,
        ),
      )
    })
  }
  return items
}
function geometry(square = false) {
  const shape = new T.Shape(),
    r = 0.056
  shape.moveTo(-0.5 + r, -0.7)
  shape.lineTo(0.5 - r, -0.7)
  shape.quadraticCurveTo(0.5, -0.7, 0.5, -0.7 + r)
  shape.lineTo(0.5, 0.7 - r)
  shape.quadraticCurveTo(0.5, 0.7, 0.5 - r, 0.7)
  shape.lineTo(-0.5 + r, 0.7)
  shape.quadraticCurveTo(-0.5, 0.7, -0.5, 0.7 - r)
  shape.lineTo(-0.5, -0.7 + r)
  shape.quadraticCurveTo(-0.5, -0.7, -0.5 + r, -0.7)
  const geo = new T.ExtrudeGeometry(shape, {
    depth: 0.009,
    bevelSize: 0.003,
    bevelThickness: 0.003,
    bevelSegments: 2,
    curveSegments: 6,
  })
  geo.translate(0, 0, -0.0045)
  if (square) geo.scale(1, 1 / 1.4, 3)
  return geo
}
function shadowMap() {
  const c = document.createElement('canvas')
  c.width = 224
  c.height = 288
  const ctx = c.getContext('2d')!
  ctx.filter = 'blur(12px)'
  ctx.fillStyle = '#000'
  ctx.beginPath()
  ctx.roundRect(32, 32, 160, 224, 12)
  ctx.fill()
  return new T.CanvasTexture(c)
}
type Sprite = {
  root: T.Group
  shadow: T.Mesh
  front: T.Mesh<T.PlaneGeometry, T.MeshBasicMaterial>
  back: T.Mesh<T.PlaneGeometry, T.MeshBasicMaterial>
  pose: Pose
}
export class Table {
  private renderer?: T.WebGLRenderer
  private showcase?: Showcase
  private scene = new T.Scene()
  private camera = new T.OrthographicCamera(-1, 1, 1, -1, 1, 2000)
  private body = geometry()
  private tile = geometry(true)
  private plane = new T.PlaneGeometry()
  private edge = new T.MeshStandardMaterial({ color: 0xeee1c6, roughness: 0.82 })
  private shadow = new T.MeshBasicMaterial({
    map: shadowMap(),
    transparent: true,
    opacity: 0.55,
    depthWrite: false,
  })
  private textures = new Map<string, T.MeshBasicMaterial>()
  private loader = new T.TextureLoader()
  private sprites = new Map<string, Sprite>()
  private target?: HTMLElement
  private game: Game | null = null
  private theme!: Theme
  private ratio = 1.5
  private frame = 0
  private textureFrame = 0
  private bounds = ''
  private played?: string
  private resize = new ResizeObserver(() => {
    if (this.target && this.bounds !== this.target.clientWidth + 'x' + this.target.clientHeight)
      this.paint(0)
  })
  constructor() {
    this.camera.position.z = 900
    const light = new T.DirectionalLight(0xfff3d6, 1.8)
    light.position.set(-3, 6, 6)
    this.scene.add(new T.HemisphereLight(0xffffff, 0x7f8064, 1.6), light)
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('webgl2', { alpha: true, antialias: true })
    if (context) this.renderer = new T.WebGLRenderer({ canvas, context, alpha: true, antialias: true })
  }
  mount(el: HTMLElement, g: Game | null, t: Theme, ratio: number, ms: number, played?: string) {
    if (this.target !== el) {
      this.resize.disconnect()
      this.target = el
      this.resize.observe(el)
      if (this.renderer) el.replaceChildren(this.renderer.domElement)
    }
    this.game = g
    this.theme = t
    this.ratio = ratio
    this.played = played
    this.paint(ms)
  }
  private render = () => {
    const r = this.renderer,
      el = this.target
    if (!r || !el || !el.clientWidth || !el.clientHeight) return
    r.shadowMap.enabled = !this.game
    if (this.game) r.render(this.scene, this.camera)
    else {
      this.showcase ??= new Showcase()
      this.showcase.draw(r, el.clientWidth, el.clientHeight, (id) => this.material(id).map!)
    }
  }
  private material(art: string) {
    const url = face(this.theme, art)
    let mat = this.textures.get(url)
    if (!mat) {
      const texture = this.loader.load(
        url,
        () => {
          if (this.textureFrame) return
          this.textureFrame = requestAnimationFrame(() => {
            this.textureFrame = 0
            this.render()
          })
        },
        undefined,
        () => console.warn('无法加载牌面', url),
      )
      texture.colorSpace = T.SRGBColorSpace
      texture.anisotropy = 4
      mat = new T.MeshBasicMaterial({ map: texture, alphaTest: 0.4 })
      this.textures.set(url, mat)
    }
    return mat
  }
  private make(pose: Pose, square: boolean) {
    const root = new T.Group(),
      shadow = new T.Mesh(this.plane, this.shadow)
    const front = new T.Mesh(this.plane, this.material('back')),
      back = new T.Mesh(this.plane, this.material('back'))
    front.scale.y = back.scale.y = square ? 1 : 1.4
    front.position.z = square ? 0.025 : 0.009
    back.position.z = -front.position.z
    back.rotation.y = Math.PI
    root.add(new T.Mesh(square ? this.tile : this.body, this.edge), front, back)
    this.scene.add(root, shadow)
    return { root, shadow, front, back, pose }
  }
  private paint(ms: number) {
    const el = this.target
    if (!el) return
    const w = el.clientWidth,
      h = el.clientHeight
    if (!w || !h) return
    this.bounds = w + 'x' + h
    cancelAnimationFrame(this.frame)
    const r = this.renderer
    if (r) {
      const ratio = Math.min(devicePixelRatio, this.ratio)
      if (r.getPixelRatio() !== ratio) r.setPixelRatio(ratio)
      if (r.domElement.width !== Math.floor(w * ratio) || r.domElement.height !== Math.floor(h * ratio))
        r.setSize(w, h, false)
    }
    if (!this.game) {
      for (const { root, shadow } of this.sprites.values()) this.scene.remove(root, shadow)
      this.sprites.clear()
      el.setAttribute('aria-label', showcaseLabel)
      if (r) this.render()
      else fallbackShowcase(el, w, h, (id) => face(this.theme, id))
      return
    }
    const items = layout(this.game, w, h)
    const own = items.find((i) => i.key.startsWith('P1-') && i.key.endsWith('-hidden'))
    const tag = document.getElementById('privateCard')
    if (tag && own) {
      tag.style.left = w / 2 + own.x + 'px'
      tag.style.top = h / 2 - own.y + own.w * 0.7 + 'px'
      tag.hidden = !!this.game?.result
    }
    if (this.played) items.push(card('played', this.played, 0, 0, Math.min(h * 0.31, 190), 180))
    el.setAttribute('aria-label', items.map((i) => (i.art === 'back' ? '暗牌' : i.art)).join('、'))
    if (!r) {
      el.replaceChildren(
        ...items.map((i) => {
          const img = new Image()
          img.src = face(this.theme, i.art)
          img.alt = i.art === 'back' ? '暗牌' : i.art
          img.dataset.key = i.key
          img.style.cssText =
            'position:absolute;filter:drop-shadow(0 10px 10px #0006);width:' +
            i.w +
            'px;left:' +
            (w / 2 + i.x - i.w / 2) +
            'px;top:' +
            (h / 2 - i.y - i.w * (i.key === 'played' ? 0.5 : 0.7)) +
            'px;transform:rotate(' +
            -i.angle +
            'rad)'
          if (
            ms &&
            i.key !== 'played' &&
            !Array.from(el.querySelectorAll('img')).some((prev) => prev.dataset.key === i.key)
          )
            img.animate(
              [
                { transform: 'translateX(' + (w / 2 - i.x + i.w) + 'px) rotate(11deg)' },
                { transform: 'rotate(' + -i.angle + 'rad)' },
              ],
              { duration: ms, easing: 'ease-out' },
            )
          return img
        }),
      )
      return
    }
    Object.assign(this.camera, { left: -w / 2, right: w / 2, top: h / 2, bottom: -h / 2 })
    this.camera.updateProjectionMatrix()
    for (const [key, s] of this.sprites)
      if (!items.some((i) => i.key === key)) {
        this.scene.remove(s.root, s.shadow)
        this.sprites.delete(key)
      }
    const tracks = items.map((end, i) => {
      const old = this.sprites.get(end.key)
      const startPose =
        end.key === 'played'
          ? {
              ...end,
              x: this.game?.turn === 'P1' ? w * 0.47 : 0,
              y: this.game?.turn === 'P1' ? -h * 0.18 : h * 0.45,
              angle: -0.18,
              flip: 0,
              w: end.w * 0.55,
            }
          : { ...end, x: w / 2 + end.w, y: end.y * 0.91, angle: end.angle - 0.18 }
      const s = old ?? this.make(startPose, end.key === 'played')
      this.sprites.set(end.key, s)
      s.front.material = this.material(end.art)
      s.back.material = this.material(end.key === 'played' ? end.art : 'back')
      return {
        s,
        from: { ...s.pose },
        end,
        delay: old || end.key === 'played' ? 0 : Math.min(i * 0.065, 0.28),
      }
    })
    const start = performance.now()
    const draw = (time: number) => {
      const t = ms ? Math.min(1, Math.max(0, (time - start) / ms)) : 1
      for (const { s, from, end, delay } of tracks) {
        const u = Math.min(1, Math.max(0, (t - delay) / (1 - delay)) * (end.key === 'played' ? 2.6 : 1)),
          k = u * u * (3 - 2 * u)
        const p = s.pose
        for (const f of ['x', 'y', 'z', 'angle', 'flip', 'w'] as const)
          p[f] = from[f] + (end[f] - from[f]) * k
        const lift = from.flip !== end.flip || Math.abs(from.x - end.x) > 5 ? Math.sin(u * Math.PI) : 0
        const arc = lift * end.w * 0.055
        s.root.position.set(p.x, p.y + arc, p.z + lift * 120)
        s.root.scale.setScalar(p.w)
        // Keep the dealt face fixed. Only an existing hidden card turns at showdown.
        s.root.rotation.set(0, p.flip, p.angle + lift * 0.045, 'ZXY')
        s.shadow.position.set(p.x + 3, p.y + arc - 6 - lift * 18, p.z - 2)
        s.shadow.rotation.z = s.root.rotation.z
        s.shadow.scale.set(
          p.w * 1.4 * Math.max(0.08, Math.abs(Math.cos(p.flip))),
          p.w * (end.key === 'played' ? 1.35 : 1.8),
          1,
        )
      }
      if (tag && own && !this.game?.result) {
        const track = tracks.find((x) => x.end === own)
        tag.hidden = !!track && Math.abs(track.s.pose.x - own.x) > 1
      }
      this.render()
      if (t < 1) this.frame = requestAnimationFrame(draw)
    }
    draw(start)
  }
}
