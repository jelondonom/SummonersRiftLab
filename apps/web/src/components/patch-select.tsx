import type { PatchRelease } from "@/lib/api/client";

export function PatchSelect({ releases, value }: { releases: PatchRelease[]; value: string }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      Parche
      <select
        key={value}
        name="parche"
        defaultValue={value}
        className="rounded border border-line bg-surface px-3 py-2"
      >
        {releases.map((release) => (
          <option key={release.patch} value={release.patch}>
            {release.patch}
            {release.latest ? " (último)" : ""}
          </option>
        ))}
      </select>
    </label>
  );
}
