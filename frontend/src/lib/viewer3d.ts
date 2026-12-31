// Trình xem 3D (three.js) cho glb máy chủ sinh từ IFC: xoay, phóng, ba góc nhìn, lọc theo tầng, bấm chọn cấu kiện.
// Viết kiểu lớp thường (không phụ thuộc React); màn kết quả bọc lại trong Viewer3D.tsx.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { visibleOnStorey } from "./project/status";
import type { BuildingElement, Tang } from "./project/types";

export type ViewAngle = "phoi_canh" | "mat_truoc" | "tu_tren";
const BACKGROUND = "#e9edf2"; // nền khung xem (token --mat-phu)
const GROUND = "#dde5d6"; // mặt đất quanh nhà, tan dần vào nền
const HIGHLIGHT = "#4f86e3"; // cấu kiện đang chọn: một màu nhấn, không pha với màu vật liệu (đỏ + xanh ra tím)

// Hướng nhìn tới tâm nhà (toạ độ glTF: Y lên, mặt trước nhà quay về +Z).
const VIEW_DIRECTIONS: Record<ViewAngle, [number, number, number]> = {
  phoi_canh: [-1, 0.8, 1.4],
  mat_truoc: [0, 0.12, 1],
  tu_tren: [0, 1, 0.0001],
};

export class ModelViewer {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(40, 1, 0.1, 2000);
  private controls: OrbitControls;
  private model: THREE.Object3D | null = null;
  private sun: THREE.DirectionalLight;
  private storeys: Tang[] = [];
  private selectedId: string | null = null;
  private view: ViewAngle = "phoi_canh";
  private originalMaterials = new Map<THREE.Mesh, THREE.Material | THREE.Material[]>();
  private resize: ResizeObserver;
  private frame = 0;
  private pressed = { x: 0, y: 0 };
  private userMoved = false; // người dùng đã tự xoay/phóng: đổi cỡ khung thì không đặt lại camera
  onSelect: (c: BuildingElement | null) => void = () => {};

  constructor(private host: HTMLElement) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    host.appendChild(this.renderer.domElement);
    this.scene.background = new THREE.Color(BACKGROUND);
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
    const before = new THREE.Vector3();
    this.controls.addEventListener("start", () => before.copy(this.camera.position));
    this.controls.addEventListener("end", () => {
      if (this.camera.position.distanceTo(before) > 1e-3) this.userMoved = true;
    });
    this.resize = new ResizeObserver(() => this.fitSize());
    this.resize.observe(host);
    this.fitSize();
    const el = this.renderer.domElement;
    el.addEventListener("pointerdown", (e) => (this.pressed = { x: e.clientX, y: e.clientY }));
    el.addEventListener("pointerup", (e) => {
      if (Math.hypot(e.clientX - this.pressed.x, e.clientY - this.pressed.y) < 5) this.pickAt(e.clientX, e.clientY);
    });
    const draw = () => {
      this.frame = requestAnimationFrame(draw);
      if (!this.host.clientWidth) return; // thẻ 3D đang ẩn: không vẽ
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
    };
    draw();
  }

  async load(url: string): Promise<Tang[]> {
    const gltf = await new GLTFLoader().loadAsync(url);
    this.model = gltf.scene;
    this.storeys = (gltf.scene.userData.tang as Tang[] | undefined) ?? [];
    const edgeMaterial = new THREE.LineBasicMaterial({ color: "#3b3f46", transparent: true, opacity: 0.28 });
    gltf.scene.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const transparent = [o.material].flat().some((m: THREE.Material) => m.transparent);
      o.castShadow = !transparent; // kính không đổ bóng vào nhà
      o.receiveShadow = true;
      // nét cạnh kiểu bản vẽ kiến trúc
      o.add(new THREE.LineSegments(new THREE.EdgesGeometry(o.geometry, 30), edgeMaterial));
    });
    this.scene.add(gltf.scene);
    const box = new THREE.Box3().setFromObject(gltf.scene);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    // Mặt đất: đĩa tròn tô dải màu từ màu đất ra màu nền (không thấy mép), thêm một lớp chỉ hứng bóng.
    const radius = Math.max(size.x, size.z) * 4 + 40;
    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(radius, 72),
      new THREE.MeshBasicMaterial({ map: groundGradient(Math.max(size.x, size.z) / radius), toneMapped: false }),
    );
    const shadow = new THREE.Mesh(new THREE.CircleGeometry(radius, 72), new THREE.ShadowMaterial({ opacity: 0.2 }));
    shadow.receiveShadow = true;
    for (const [m, y] of [
      [ground, -0.03],
      [shadow, -0.02],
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
    this.setView(this.view);
    return this.storeys;
  }

  setView(view: ViewAngle): void {
    this.view = view;
    if (!this.model) return;
    const box = new THREE.Box3().setFromObject(this.model);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const dir = new THREE.Vector3(...VIEW_DIRECTIONS[view]).normalize();
    // Vừa khít quả cầu bao nhà theo cả góc nhìn dọc lẫn ngang (khung hẹp như điện thoại thì lùi xa hơn).
    const r = size.length() / 2;
    const verticalFov = (this.camera.fov * Math.PI) / 180;
    const horizontalFov = 2 * Math.atan(Math.tan(verticalFov / 2) * this.camera.aspect);
    const distance = r / Math.sin(Math.min(verticalFov, horizontalFov) / 2);
    this.camera.position.copy(center).addScaledVector(dir, distance);
    this.controls.target.copy(center);
    this.controls.minDistance = r * 0.2;
    this.controls.maxDistance = distance * 3;
    this.camera.near = Math.max(0.05, r / 200);
    this.camera.far = distance * 10 + r * 10;
    this.camera.updateProjectionMatrix();
    this.controls.update();
    this.userMoved = false;
  }

  showStorey(chosen: string | null): void {
    this.model?.traverse((o) => {
      const storey = o.userData?.tang;
      if (typeof storey === "string" && o.userData.id) o.visible = visibleOnStorey(storey, this.storeys, chosen);
    });
  }

  highlight(id: string | null): void {
    for (const [mesh, mat] of this.originalMaterials) {
      [mesh.material].flat().forEach((m: THREE.Material) => m.dispose()); // bản chép tô màu chọn
      mesh.material = mat;
    }
    this.originalMaterials.clear();
    this.selectedId = id;
    if (!id || !this.model) return;
    // Tìm theo extras, không theo tên node: GLTFLoader đổi tên có ký tự lạ hoặc trùng.
    let node: THREE.Object3D | undefined;
    this.model.traverse((o) => {
      if (!node && o.userData?.id === id) node = o;
    });
    node?.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      this.originalMaterials.set(o, o.material);
      const tinted = (m: THREE.Material) => {
        const c = (m as THREE.MeshStandardMaterial).clone();
        c.color.set(HIGHLIGHT);
        c.emissive.set(HIGHLIGHT);
        c.emissiveIntensity = 0.25;
        return c;
      };
      o.material = Array.isArray(o.material) ? o.material.map(tinted) : tinted(o.material);
    });
  }

  private pickAt(x: number, y: number): void {
    if (!this.model) return;
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, this.camera);
    const hit = ray
      .intersectObject(this.model, true)
      .find((h) => h.object instanceof THREE.Mesh && this.isVisible(h.object));
    let o: THREE.Object3D | null = hit?.object ?? null;
    while (o && !o.userData?.id) o = o.parent;
    const info = (o?.userData as BuildingElement | undefined) ?? null;
    const id = info && info.id !== this.selectedId ? info.id : null; // bấm lại cấu kiện đang chọn thì bỏ chọn
    this.highlight(id);
    this.onSelect(id ? info : null);
  }

  private isVisible(o: THREE.Object3D): boolean {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (!p.visible) return false;
    return true;
  }

  private fitSize(): void {
    const w = this.host.clientWidth || 1;
    const h = this.host.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    if (this.model && !this.userMoved && w > 1) this.setView(this.view); // khung đổi cỡ (hiện lại thẻ 3D, xoay máy)
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.resize.disconnect();
    this.controls.dispose();
    this.highlight(null);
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

/** Ảnh dải màu tròn cho mặt đất: màu đất tới bán kính `inner` (tỉ lệ 0..1) rồi nhạt dần ra màu nền ở mép. */
function groundGradient(inner: number): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 512;
  const g = c.getContext("2d")!;
  const grad = g.createRadialGradient(256, 256, 0, 256, 256, 256);
  grad.addColorStop(0, GROUND);
  grad.addColorStop(Math.min(0.9, Math.max(0.15, inner * 1.6)), GROUND);
  grad.addColorStop(1, BACKGROUND);
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
