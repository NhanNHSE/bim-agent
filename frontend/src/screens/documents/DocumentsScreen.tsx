// Màn 4 (bản phác BanVe): bản vẽ 2D và khối lượng, chi phí của bản đã xuất. Không có cột hội thoại; thanh thẻ ở trên.
import ResultTabs from "../../components/ResultTabs";
import type { Project } from "../../lib/project/types";
import Costs from "./Costs";
import { Drawings } from "./Drawings";

export default function DocumentsScreen({ project, tab }: { project: Project; tab: "ban-ve" | "khoi-luong" }) {
  const result = project.ket_qua!;
  return (
    <div className="man-ban-ve">
      <ResultTabs projectId={project.ma} tab={tab} />
      {tab === "ban-ve" ? <Drawings project={project} result={result} /> : <Costs project={project} result={result} />}
    </div>
  );
}
