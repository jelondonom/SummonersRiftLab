// Un solo selector con los grupos publicados: no permite pedir combinaciones sin muestra.
import type { SegmentInfo } from "@/lib/api/types";
import { segmentLabel } from "@/lib/labels";
import { segmentKey } from "@/lib/segments";

export function SegmentSelect({ segments, value }: { segments: SegmentInfo[]; value: string }) {
  return (
    <label className="flex min-w-0 flex-col gap-1 text-sm">
      Grupo
      <select
        key={value}
        name="segmento"
        defaultValue={value}
        className="max-w-full rounded border border-line bg-surface px-3 py-2"
      >
        {segments.map(({ segment }) => (
          <option key={segmentKey(segment)} value={segmentKey(segment)}>
            {segmentLabel(segment)}
          </option>
        ))}
      </select>
    </label>
  );
}
