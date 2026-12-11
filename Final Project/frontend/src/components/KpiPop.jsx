import { useEffect, useRef, useState } from "react";
import Icon from "./icons.jsx";

/** Shows a detail panel next to a KPI card on hover; a click pins it open. */
export function KpiPop({ children, detail, index }) {
  const [hover, setHover] = useState(false);
  const [pinned, setPinned] = useState(false);
  const ref = useRef(null);
  const timer = useRef(null);
  useEffect(() => {
    if (!pinned) return undefined;
    const onDown = (e) => ref.current && !ref.current.contains(e.target) && setPinned(false);
    const onKey = (e) => e.key === "Escape" && setPinned(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [pinned]);
  const enter = () => { clearTimeout(timer.current); timer.current = setTimeout(() => setHover(true), 180); };
  const leave = () => { clearTimeout(timer.current); timer.current = setTimeout(() => setHover(false), 150); };
  const open = hover || pinned;
  return (
    <div ref={ref} className={`kpi-pop ${open ? "open" : ""} ${pinned ? "pinned" : ""}`} onMouseEnter={enter} onMouseLeave={leave}>
      <div role="button" tabIndex={0} aria-expanded={open} className="kpi-trigger"
        onClick={() => setPinned(!pinned)} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setPinned(!pinned))}>
        {children}
      </div>
      {open && (
        <div className={`popover ${index >= 3 ? "align-right" : ""}`} role="dialog">
          {pinned && <button className="icon-btn pop-close" onClick={() => setPinned(false)} aria-label="Close"><Icon name="x" size={15} /></button>}
          {detail}
        </div>
      )}
    </div>
  );
}

export function PopHead({ title, sub }) {
  return <div className="pop-head"><strong>{title}</strong>{sub && <span className="muted small">{sub}</span>}</div>;
}

export function PopFoot({ label, onClick }) {
  return <button className="btn ghost sm block pop-foot" onClick={onClick}>{label} →</button>;
}

