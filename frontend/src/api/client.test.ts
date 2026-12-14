import { api, ApiError, errorMessage } from "./client";

describe("errorMessage", () => {
  it("uses the server's plain detail", () => {
    expect(errorMessage(409, { detail: "REQ-015 has no evidence yet." })).toBe(
      "REQ-015 has no evidence yet.",
    );
  });
  it("flattens validation errors", () => {
    const body = { detail: [{ loc: ["body", "text"], msg: "Field required" }] };
    expect(errorMessage(422, body)).toBe("text: Field required");
  });
  it("explains an unreachable server", () => {
    expect(errorMessage(0, null)).toMatch(/could not be reached/);
  });
});

describe("api", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("throws ApiError with the server message", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ detail: "Nothing was generated." }), { status: 503 }),
        ),
    );
    await expect(api.analyze("x")).rejects.toEqual(new ApiError(503, "Nothing was generated."));
  });

  it("posts answers to the right URL", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.answer("s 1", "Q-001", { not_decided: true });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/sessions/s%201/questions/Q-001/answer",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ not_decided: true }) }),
    );
  });
});
