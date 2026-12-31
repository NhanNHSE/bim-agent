// Cây cấu trúc bản thiết kế.
import { useEffect, useState } from "react";
import { ancestors } from "../../lib/design/items";
import { designTree, type TreeNode } from "../../lib/design/tree";
import type { BanThietKe, EditorForm } from "../../lib/design/types";
import { Link } from "../../router";

/** Các nhánh đang mở. Chọn một mục thì mở các mục cha và cả chính nó (nếu nó có mục con). */
function useOpenKeys(design: BanThietKe, selected: string): [Set<string>, (key: string) => void] {
  const [openKeys, setOpenKeys] = useState<Set<string>>(new Set());
  useEffect(() => {
    setOpenKeys((open) => {
      const missing = [...ancestors(selected, design), selected].filter((key) => !open.has(key));
      return missing.length ? new Set([...open, ...missing]) : open;
    });
  }, [design, selected]);
  const toggle = (key: string) =>
    setOpenKeys((open) => {
      const next = new Set(open);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  return [openKeys, toggle];
}

type TreeProps = { projectId: string; selected: string; onSelect: (key: string) => void };

export function DesignTree({ design, form, ...rest }: TreeProps & { design: BanThietKe; form: EditorForm }) {
  const [openKeys, onToggle] = useOpenKeys(design, rest.selected);
  return <Branch {...rest} nodes={designTree(design, form)} openKeys={openKeys} onToggle={onToggle} depth={0} />;
}

function Branch({
  nodes,
  depth,
  ...rest
}: TreeProps & { nodes: TreeNode[]; openKeys: Set<string>; onToggle: (key: string) => void; depth: number }) {
  const { projectId, selected, onSelect, openKeys, onToggle } = rest;
  return (
    <ul className="ds-cay" role="list">
      {nodes.map((n) => {
        const expanded = openKeys.has(n.key);
        const label = (
          <>
            <span className="ten-nut">{n.label}</span>
            {n.detail && <span className="phu-nut">{n.detail}</span>}
          </>
        );
        return (
          <li key={n.key}>
            <div className="dong-cay" style={{ paddingLeft: 4 + depth * 16 }}>
              {n.children ? (
                <button
                  type="button"
                  className="mo-nut"
                  aria-expanded={expanded}
                  aria-label={`${expanded ? "Thu" : "Mở"} ${n.label}`}
                  onClick={() => onToggle(n.key)}
                >
                  <span aria-hidden="true">{expanded ? "▾" : "▸"}</span>
                </button>
              ) : (
                <span className="mo-nut" aria-hidden="true" />
              )}
              {n.link ? (
                <Link href={`/du-an/${projectId}/${n.link}`} className="chon-nut">
                  {label}
                  <span className="sr-only"> (mở bảng khối lượng)</span>
                </Link>
              ) : (
                <button
                  type="button"
                  className="chon-nut"
                  aria-current={n.key === selected ? "true" : undefined}
                  onClick={() => (n.key.startsWith("_khoi") ? onToggle(n.key) : onSelect(n.key))}
                >
                  {label}
                </button>
              )}
            </div>
            {n.children && expanded && <Branch {...rest} nodes={n.children} depth={depth + 1} />}
          </li>
        );
      })}
    </ul>
  );
}
