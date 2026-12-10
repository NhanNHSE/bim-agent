// Trình xem 3D (three.js) cho glb máy chủ sinh từ IFC: xoay, phóng, ba góc nhìn, lọc theo tầng, bấm chọn cấu kiện.
// Viết kiểu lớp thường (không phụ thuộc React); màn kết quả bọc lại trong Xem3D.tsx.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { hienTheoTang, type CauKien, type Tang } from "./du-an";

export type Goc = "phoi_canh" | "mat_truoc" | "tu_tren";

const NEN = "#e9edf2"; // nền khung xem (token --mat-phu)
const DAT = "#dde5d6"; // mặt đất quanh nhà, tan dần vào nền
const CHON = "#4f86e3"; // cấu kiện đang chọn: một màu nhấn, không pha với màu vật liệu (đỏ + xanh ra tím)

// Hướng nhìn tới tâm nhà (toạ độ glTF: Y lên, mặt trước nhà quay về +Z).
const HUONG: Record<Goc, [number, number, number]> = {
  phoi_canh: [-1, 0.8, 1.4],
  mat_truoc: [0, 0.12, 1],
  tu_tren: [0, 1, 0.0001],
};

export class TrinhXem {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(40, 1, 0.1, 2000);
  private controls: OrbitControls;
  private model: THREE.Object3D | null = null;
  private sun: THREE.DirectionalLight;
  private tang: Tang[] = [];
  private chonId: string | null = null;
  private goc: Goc = "phoi_canh";
  private vatLieuGoc = new Map<THREE.Mesh, THREE.Material | THREE.Material[]>();
  private resize: ResizeObserver;
  private frame = 0;
  private bam = { x: 0, y: 0 };
  private daXoay = false; // người dùng đã tự xoay/phóng: đổi cỡ khung thì không đặt lại camera
  onChon: (c: CauKien | null) => void = () => {};

  constructor(private host: HTMLElement) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    host.appendChild(this.renderer.domElement);
    this.scene.background = new THREE.Color(NEN);
    this.scene.add(new THREE.HemisphereLight("#ffffff", "#b9c2ad", 1.5));
    this.sun = new THREE.DirectionalLight("#ffffff", 2.2);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.bias = -0.0005;
    this.scene.add(this.sun, this.sun.target);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.maxPolarAngle = Math.PI / 2 - 0.02; // không chui xuống dưới đất
    // Chỉ tính là đã xoay khi camera thật sự đi (một cú bấm chọn cấu kiện cũng phát "start"/"end").
    const truoc = new THREE.Vector3();
    this.controls.addEventListener("start", () => truoc.copy(this.camera.position));
    this.controls.addEventListener("end", () => {
      if (this.camera.position.distanceTo(truoc) > 1e-3) this.daXoay = true;
    });
    this.resize = new ResizeObserver(() => this.doiCo());
    this.resize.observe(host);
    this.doiCo();
    const el = this.renderer.domElement;
    el.addEventListener("pointerdown", (e) => (this.bam = { x: e.clientX, y: e.clientY }));
    el.addEventListener("pointerup", (e) => {
      if (Math.hypot(e.clientX - this.bam.x, e.clientY - this.bam.y) < 5) this.chonTai(e.clientX, e.clientY);
    });
    const ve = () => {
      this.frame = requestAnimationFrame(ve);
      if (!this.host.clientWidth) return; // thẻ 3D đang ẩn: không vẽ
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
    };
    ve();
  }

  async tai(url: string): Promise<Tang[]> {
    const gltf = await new GLTFLoader().loadAsync(url);
    this.model = gltf.scene;
    this.tang = (gltf.scene.userData.tang as Tang[] | undefined) ?? [];
    const net = new THREE.LineBasicMaterial({ color: "#3b3f46", transparent: true, opacity: 0.28 });
    gltf.scene.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const trong = [o.material].flat().some((m: THREE.Material) => m.transparent);
      o.castShadow = !trong; // kính không đổ bóng vào nhà
      o.receiveShadow = true;
      o.add(new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 30), net)); // nét cạnh kiểu bản vẽ kiến trúc
    });
    this.scene.add(gltf.scene);
    const box = new THREE.Box3().setFromObject(gltf.scene);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    // Mặt đất: đĩa tròn tô dải màu từ màu đất ra màu nền (không thấy mép), thêm một lớp chỉ hứng bóng.
    const R = Math.max(size.x, size.z) * 4 + 40;
    const dat = new THREE.Mesh(
      new THREE.CircleGeometry(R, 72),
      new THREE.MeshBasicMaterial({ map: dayMau(Math.max(size.x, size.z) / R), toneMapped: false }),
    );
    const bong = new THREE.Mesh(new THREE.CircleGeometry(R, 72), new THREE.ShadowMaterial({ opacity: 0.2 }));
    bong.receiveShadow = true;
    for (const [m, y] of [
      [dat, -0.03],
      [bong, -0.02],
    ] as const) {
      m.rotation.x = -Math.PI / 2;
      m.position.set(center.x, box.min.y + y, center.z);
      this.scene.add(m);
    }
    const r = size.length();
    this.sun.position.set(box.max.x + r * 0.4, box.max.y + r * 0.8, box.max.z + r * 0.6);
    this.sun.target.position.copy(box.getCenter(new THREE.Vector3()));
    const cam = this.sun.shadow.camera;
    cam.left = cam.bottom = -r;
    cam.right = cam.top = r;
    cam.far = r * 4;
    cam.updateProjectionMatrix();
    this.datGoc(this.goc);
    return this.tang;
  }

  datGoc(goc: Goc): void {
    this.goc = goc;
    if (!this.model) return;
    const box = new THREE.Box3().setFromObject(this.model);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const dir = new THREE.Vector3(...HUONG[goc]).normalize();
    // Vừa khít quả cầu bao nhà theo cả góc nhìn dọc lẫn ngang (khung hẹp như điện thoại thì lùi xa hơn).
    const r = size.length() / 2;
    const doc = (this.camera.fov * Math.PI) / 180;
    const ngang = 2 * Math.atan(Math.tan(doc / 2) * this.camera.aspect);
    const xa = r / Math.sin(Math.min(doc, ngang) / 2);
    this.camera.position.copy(center).addScaledVector(dir, xa);
    this.controls.target.copy(center);
    this.controls.minDistance = r * 0.2;
    this.controls.maxDistance = xa * 3;
    this.camera.near = Math.max(0.05, r / 200);
    this.camera.far = xa * 10 + r * 10;
    this.camera.updateProjectionMatrix();
    this.controls.update();
    this.daXoay = false;
  }

  locTang(chon: string | null): void {
    this.model?.traverse((o) => {
      const t = o.userData?.tang;
      if (typeof t === "string" && o.userData.id) o.visible = hienTheoTang(t, this.tang, chon);
    });
  }

  chon(id: string | null): void {
    for (const [mesh, mat] of this.vatLieuGoc) {
      [mesh.material].flat().forEach((m: THREE.Material) => m.dispose()); // bản chép tô màu chọn
      mesh.material = mat;
    }
    this.vatLieuGoc.clear();
    this.chonId = id;
    if (!id || !this.model) return;
    // Tìm theo extras, không theo tên node: GLTFLoader đổi tên có ký tự lạ hoặc trùng.
    let node: THREE.Object3D | undefined;
    this.model.traverse((o) => {
      if (!node && o.userData?.id === id) node = o;
    });
    node?.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      this.vatLieuGoc.set(o, o.material);
      const doi = (m: THREE.Material) => {
        const c = (m as THREE.MeshStandardMaterial).clone();
        c.color.set(CHON);
        c.emissive.set(CHON);
        c.emissiveIntensity = 0.25;
        return c;
      };
      o.material = Array.isArray(o.material) ? o.material.map(doi) : doi(o.material);
    });
  }

  private chonTai(x: number, y: number): void {
    if (!this.model) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, this.camera);
    const hit = ray
      .intersectObject(this.model, true)
      .find((h) => h.object instanceof THREE.Mesh && this.thayDuoc(h.object));
    let o: THREE.Object3D | null = hit?.object ?? null;
    while (o && !o.userData?.id) o = o.parent;
    const info = (o?.userData as CauKien | undefined) ?? null;
    const id = info && info.id !== this.chonId ? info.id : null; // bấm lại cấu kiện đang chọn thì bỏ chọn
    this.chon(id);
    this.onChon(id ? info : null);
  }

  private thayDuoc(o: THREE.Object3D): boolean {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (!p.visible) return false;
    return true;
  }

  private doiCo(): void {
    const w = this.host.clientWidth || 1;
    const h = this.host.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    if (this.model && !this.daXoay && w > 1) this.datGoc(this.goc); // khung đổi cỡ (hiện lại thẻ 3D, xoay máy)
  }

  huy(): void {
    cancelAnimationFrame(this.frame);
    this.resize.disconnect();
    this.controls.dispose();
    this.chon(null);
    this.scene.traverse((o) => {
      if (o instanceof THREE.Mesh || o instanceof THREE.LineSegments) {
        o.geometry.dispose();
        [o.material].flat().forEach((m: THREE.Material) => {
          (m as THREE.MeshBasicMaterial).map?.dispose();
          m.dispose();
        });
      }
    });
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}

/** Ảnh dải màu tròn cho mặt đất: màu đất tới bán kính `trong` (tỉ lệ 0..1) rồi nhạt dần ra màu nền ở mép. */
function dayMau(trong: number): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 512;
  const g = c.getContext("2d")!;
  const grad = g.createRadialGradient(256, 256, 0, 256, 256, 256);
  grad.addColorStop(0, DAT);
  grad.addColorStop(Math.min(0.9, Math.max(0.15, trong * 1.6)), DAT);
  grad.addColorStop(1, NEN);
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
