const mockApiGet = jest.fn();
const mockQuery = jest.fn();

jest.mock("@/controllers/API/api", () => ({ api: { get: mockApiGet } }));

jest.mock("@/controllers/API/helpers/constants", () => ({
  getURL: jest.fn(() => "/api/v1/flows"),
}));

jest.mock("@/controllers/API/services/request-processor", () => ({
  UseRequestProcessor: jest.fn(() => ({ query: mockQuery })),
}));

import { useGetMcpCompatibility } from "../use-get-mcp-compatibility";

describe("useGetMcpCompatibility", () => {
  it("should_compare_the_requested_versions_without_keeping_the_answer", async () => {
    const result = { compatible: true, changes: [] };
    mockApiGet.mockResolvedValueOnce({ data: result });

    useGetMcpCompatibility({ flowId: "flow-1", targetVersionId: "v2" });
    const [, queryFn, options] = mockQuery.mock.calls[0];

    await expect(queryFn()).resolves.toEqual(result);
    expect(mockApiGet).toHaveBeenCalledWith(
      "/api/v1/flows/flow-1/versions/mcp-compatibility",
      { params: { base_version_id: undefined, target_version_id: "v2" } },
    );
    expect(options.gcTime).toBe(0);
  });
});
