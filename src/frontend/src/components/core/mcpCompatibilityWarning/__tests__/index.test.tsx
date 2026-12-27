import { render, screen } from "@testing-library/react";
import type { McpInputChange } from "@/types/flow/version";
import { axe } from "@/utils/a11y-test";

const mockQuery = jest.fn();
jest.mock(
  "@/controllers/API/queries/flow-version/use-get-mcp-compatibility",
  () => ({
    useGetMcpCompatibility: (params: unknown) => mockQuery(params),
  }),
);

import McpCompatibilityWarning from "..";

const change = (overrides: Partial<McpInputChange>): McpInputChange => ({
  kind: "required_field_added",
  field: "region",
  removed_values: [],
  sample_request: { query: "example" },
  ...overrides,
});

const renderWith = (result: Record<string, unknown>) => {
  mockQuery.mockReturnValue({ isError: false, ...result });
  return render(
    <McpCompatibilityWarning
      flowId="flow-1"
      baseVersionId="v1"
      targetVersionId="v2"
    />,
  );
};

describe("McpCompatibilityWarning", () => {
  it("should_name_the_field_and_show_the_failing_request", async () => {
    const { container } = renderWith({
      data: { compatible: false, changes: [change({})] },
    });

    expect(mockQuery).toHaveBeenCalledWith({
      flowId: "flow-1",
      baseVersionId: "v1",
      targetVersionId: "v2",
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "New required input: region",
    );
    expect(screen.getByText('{"query":"example"}')).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("should_describe_every_kind_of_change", () => {
    renderWith({
      data: {
        compatible: false,
        changes: [
          change({ kind: "field_became_required", field: "a" }),
          change({
            kind: "enum_values_removed",
            field: "b",
            removed_values: ["eu", 2],
          }),
          change({ kind: "accepted_values_narrowed", field: "c" }),
        ],
      },
    });

    expect(screen.getByText("a is now required")).toBeInTheDocument();
    expect(
      screen.getByText('b no longer accepts: "eu", 2'),
    ).toBeInTheDocument();
    expect(
      screen.getByText("c no longer accepts some of its earlier values"),
    ).toBeInTheDocument();
  });

  it.each([
    ["loading", { data: undefined }],
    ["compatible", { data: { compatible: true, changes: [] } }],
  ])("should_render_nothing_when_%s", (_state, result) => {
    const { container } = renderWith(result);
    expect(container).toBeEmptyDOMElement();
  });

  it("should_say_so_when_the_check_fails", () => {
    renderWith({ data: undefined, isError: true });
    expect(
      screen.getByTestId("mcp-compatibility-check-failed"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
