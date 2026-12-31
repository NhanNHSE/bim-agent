// Theo dõi một dự án trực tiếp: máy chủ gửi ảnh chụp mới qua Server-Sent Events mỗi khi file của dự án đổi.
import { useEffect, useState } from "react";
import { getJson, projectApi } from "../api";
import type { Project } from "../lib/project/types";

export function useProject(projectId: string): {
  project: Project | null;
  error: string | null;
  disconnected: boolean;
} {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [disconnected, setDisconnected] = useState(false);

  useEffect(() => {
    setProject(null);
    setError(null);
    const url = projectApi(projectId);
    const es = new EventSource(`${url}/su-kien`);
    es.addEventListener("du-an", (e) => {
      setProject(JSON.parse((e as MessageEvent<string>).data) as Project);
      setDisconnected(false);
    });
    es.onerror = () => {
      if (es.readyState === EventSource.CLOSED) {
        // Máy chủ từ chối hẳn (vd không có dự án): hỏi API thường để có câu lỗi đọc được.
        getJson<Project>(url).then(setProject, (err: Error) => setError(err.message));
      } else {
        setDisconnected(true); // trình duyệt tự kết nối lại
      }
    };
    return () => es.close();
  }, [projectId]);

  return { project, error, disconnected };
}
