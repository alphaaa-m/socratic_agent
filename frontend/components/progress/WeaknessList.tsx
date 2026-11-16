import type { ProgressTag } from "@/types/api";

export function WeaknessList({ title, items, emptyText }: { title: string; items: ProgressTag[]; emptyText: string }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {items.length ? (
        <ul className="tag-list">{items.map((item) => <li className="progress-tag" key={item.name}>{item.name}<span>Seen {item.count}×</span></li>)}</ul>
      ) : <p className="muted">{emptyText}</p>}
    </section>
  );
}
