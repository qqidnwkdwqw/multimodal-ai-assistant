import { useEffect, useRef, useState } from "react";

/** 简易虚拟列表：仅渲染可视区域内的行（长列表性能）。 */
export function VirtualList<T>({
  items,
  rowHeight = 36,
  overscan = 6,
  renderRow,
  className,
}: {
  items: T[];
  rowHeight?: number;
  overscan?: number;
  renderRow: (item: T, index: number) => React.ReactNode;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [viewport, setViewport] = useState({ scrollTop: 0, height: 600 });

  useEffect(() => {
    const container = containerRef.current;

    if (!container) return;

    const update = () => {
      setViewport({
        scrollTop: container.scrollTop,
        height: container.clientHeight,
      });
    };

    update();
    container.addEventListener("scroll", update);
    window.addEventListener("resize", update);

    return () => {
      container.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  const startIndex = Math.max(
    Math.floor(viewport.scrollTop / rowHeight) - overscan,
    0,
  );
  const endIndex = Math.min(
    Math.ceil((viewport.scrollTop + viewport.height) / rowHeight) + overscan,
    items.length,
  );

  const visible = items.slice(startIndex, endIndex);

  return (
    <div
      ref={containerRef}
      className={className ?? "h-full overflow-auto"}
    >
      <div
        style={{
          height: items.length * rowHeight,
          position: "relative",
        }}
      >
        {visible.map((item, offset) => {
          const index = startIndex + offset;

          return (
            <div
              key={index}
              style={{
                position: "absolute",
                top: index * rowHeight,
                left: 0,
                right: 0,
                height: rowHeight,
              }}
            >
              {renderRow(item, index)}
            </div>
          );
        })}
      </div>
    </div>
  );
}
