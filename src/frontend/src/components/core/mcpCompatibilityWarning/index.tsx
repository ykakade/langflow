import { useTranslation } from "react-i18next";
import ForwardedIconComponent from "@/components/common/genericIconComponent";
import { useGetMcpCompatibility } from "@/controllers/API/queries/flow-version/use-get-mcp-compatibility";
import type { McpInputChange } from "@/types/flow/version";

interface McpCompatibilityWarningProps {
  flowId: string;
  /** Version callers use today. Omitted, the saved flow. */
  baseVersionId?: string;
  /** Version about to be published. Omitted, the saved flow. */
  targetVersionId?: string;
}

type Translate = ReturnType<typeof useTranslation>["t"];

function describeChange(change: McpInputChange, t: Translate): string {
  const { field } = change;
  switch (change.kind) {
    case "required_field_added":
      return t("mcpCompatibility.requiredFieldAdded", { field });
    case "field_became_required":
      return t("mcpCompatibility.fieldBecameRequired", { field });
    case "enum_values_removed":
      return t("mcpCompatibility.enumValuesRemoved", {
        field,
        values: change.removed_values
          .map((value) => JSON.stringify(value))
          .join(", "),
      });
    case "accepted_values_narrowed":
      return t("mcpCompatibility.acceptedValuesNarrowed", { field });
  }
}

/** Advisory only: it never blocks the action it sits next to. */
export default function McpCompatibilityWarning({
  flowId,
  baseVersionId,
  targetVersionId,
}: McpCompatibilityWarningProps) {
  const { t } = useTranslation();
  const { data, isError } = useGetMcpCompatibility({
    flowId,
    baseVersionId,
    targetVersionId,
  });

  if (isError) {
    return (
      <p
        role="status"
        className="text-sm text-muted-foreground"
        data-testid="mcp-compatibility-check-failed"
      >
        {t("mcpCompatibility.checkFailed")}
      </p>
    );
  }

  if (!data || data.changes.length === 0) return null;

  return (
    <div
      role="alert"
      className="flex gap-3 rounded-lg border border-warning bg-warning/30 px-4 py-3 text-sm"
      data-testid="mcp-compatibility-warning"
    >
      <ForwardedIconComponent
        name="TriangleAlert"
        className="mt-0.5 h-4 w-4 shrink-0"
      />
      <div className="min-w-0 flex-1 space-y-2">
        <p className="font-semibold">{t("mcpCompatibility.title")}</p>
        <p>{t("mcpCompatibility.description")}</p>
        <ul className="space-y-2">
          {data.changes.map((change) => (
            <li key={`${change.kind}:${change.field}`}>
              <p className="break-words font-medium">
                {describeChange(change, t)}
              </p>
              <p className="text-xs">{t("mcpCompatibility.sampleRequest")}</p>
              <code className="block whitespace-pre-wrap break-all text-xs">
                {JSON.stringify(change.sample_request)}
              </code>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
