import { useState } from "react";
import { Button } from "../../primitives";

/** Shows the first N items of a long list and expands for the rest. Shared by Risks, Better Ideas,
 * Growth and AI Strategist. */
export function useShowMore<T>(items: T[], initialCount: number) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? items : items.slice(0, initialCount);
  const hiddenCount = items.length - visible.length;
  return { visible, expanded, setExpanded, hiddenCount };
}

export function ShowMoreButton({
  hiddenCount,
  onClick,
  itemLabel = "more",
}: {
  hiddenCount: number;
  onClick: () => void;
  itemLabel?: string;
}) {
  if (hiddenCount <= 0) return null;
  return (
    <Button variant="ghost" onClick={onClick} className="mt-4">
      Show {hiddenCount} {itemLabel}
    </Button>
  );
}
