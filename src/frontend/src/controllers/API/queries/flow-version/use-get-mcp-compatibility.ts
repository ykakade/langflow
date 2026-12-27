import type { useQueryFunctionType } from "@/types/api";
import type { McpCompatibility } from "@/types/flow/version";
import { api } from "../../api";
import { getURL } from "../../helpers/constants";
import { UseRequestProcessor } from "../../services/request-processor";

interface McpCompatibilityParams {
  flowId: string;
  /** Version callers use today. Omitted, the saved flow. */
  baseVersionId?: string;
  /** Version about to be published. Omitted, the saved flow. */
  targetVersionId?: string;
}

export const useGetMcpCompatibility: useQueryFunctionType<
  McpCompatibilityParams,
  McpCompatibility
> = ({ flowId, baseVersionId, targetVersionId }, options) => {
  const { query } = UseRequestProcessor();

  const getMcpCompatibility = async (): Promise<McpCompatibility> => {
    const { data } = await api.get<McpCompatibility>(
      `${getURL("FLOWS")}/${flowId}/versions/mcp-compatibility`,
      {
        params: {
          base_version_id: baseVersionId,
          target_version_id: targetVersionId,
        },
      },
    );
    return data;
  };

  return query(
    ["useGetMcpCompatibility", { flowId, baseVersionId, targetVersionId }],
    getMcpCompatibility,
    {
      // The saved flow changes under the same key, so an earlier answer must
      // not be shown for the next publish.
      gcTime: 0,
      ...options,
    },
  );
};
