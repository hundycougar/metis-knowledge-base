import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "./App";

type FetchResponse = { ok: boolean; status?: number; json: () => Promise<object> };

function response(body: object, status = 200): FetchResponse {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function mockFetch(
  handler: (url: string, options?: RequestInit) => FetchResponse,
) {
  const fetchMock = vi.fn((url: string, options?: RequestInit) =>
    Promise.resolve(handler(url, options)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

type FetchOverride =
  | object
  | ((url: string, options?: RequestInit) => FetchResponse);

function authenticatedWorkspaceFetch(overrides: Record<string, FetchOverride> = {}) {
  return mockFetch((url, options) => {
    const override = overrides[url];
    if (typeof override === "function") return override(url, options);
    return response(
      override ??
        ({
          "/api/v1/auth/session": {
            authenticated: true,
            user: { id: "owner-id", username: "owner" },
          },
          "/api/v1/areas": [],
          "/api/v1/projects": [],
          "/api/v1/tasks": [],
          "/api/v1/inbox": [],
          "/api/v1/knowledge": { results: [] },
          "/api/v1/people": [],
          "/api/v1/context/today": {
            now: "2026-08-25T12:00:00+00:00",
            task_counts: {},
            active_project_count: 0,
          },
        }[url] ?? {}),
    );
  });
}

async function renderAuthenticatedApp(overrides: Record<string, FetchOverride> = {}) {
  const fetchMock = authenticatedWorkspaceFetch(overrides);
  render(<App />);
  await screen.findByRole("button", { name: "Refresh workspace" });
  return fetchMock;
}

function requestFor(
  fetchMock: ReturnType<typeof mockFetch>,
  url: string,
  method: string,
) {
  return fetchMock.mock.calls.find(
    ([called, options]) =>
      called === url && (options as RequestInit | undefined)?.method === method,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("App session authentication", () => {
  it("removes the bearer-token prompt and persisted browser credential behavior", async () => {
    const fetchMock = mockFetch((url) => {
      expect(url).toBe("/api/v1/auth/session");
      return response({ authenticated: false });
    });

    render(<App />);

    await screen.findByRole("heading", { name: "Sign in" });
    expect(screen.queryByLabelText(/api.*token/i)).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText(/token/i)).not.toBeInTheDocument();
    expect(sessionStorage.length).toBe(0);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/session",
      expect.objectContaining({ credentials: "same-origin" }),
    );
  });

  it("loads an unauthenticated session into an accessible, focused login form", async () => {
    mockFetch(() => response({ authenticated: false }));
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText("Username")).toHaveAttribute(
      "autocomplete",
      "username",
    );
    expect(screen.getByLabelText("Password")).toHaveAttribute(
      "autocomplete",
      "current-password",
    );
    expect(screen.getByLabelText("Username")).toHaveFocus();
  });

  it("loads an authenticated session and preserves the accessible workspace shell", async () => {
    await renderAuthenticatedApp();

    expect(screen.getByText("Signed in as owner")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Logout" })).toBeInTheDocument();
    expect(screen.getByRole("tablist", { name: "Workspace sections" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Quick capture" })).toBeInTheDocument();
  });

  it("logs in with a transient password, clears it, and refreshes the workspace with cookies only", async () => {
    const fetchMock = mockFetch((url) => {
      if (url === "/api/v1/auth/session") return response({ authenticated: false });
      if (url === "/api/v1/auth/login") {
        return response({
          authenticated: true,
          user: { id: "owner-id", username: "owner" },
        });
      }
      return response(
        {
          "/api/v1/areas": [],
          "/api/v1/projects": [],
          "/api/v1/tasks": [],
          "/api/v1/inbox": [],
          "/api/v1/knowledge": { results: [] },
          "/api/v1/people": [],
          "/api/v1/context/today": {
            now: "2026-08-25T12:00:00+00:00",
            task_counts: {},
            active_project_count: 0,
          },
        }[url] ?? {},
      );
    });
    render(<App />);
    await screen.findByRole("heading", { name: "Sign in" });

    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "owner" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret" } });
    fireEvent.submit(screen.getByRole("form", { name: "Sign in" }));

    await screen.findByRole("button", { name: "Refresh workspace" });
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    const [url, options] = fetchMock.mock.calls.find(
      ([calledUrl]) => calledUrl === "/api/v1/auth/login",
    ) as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/login");
    expect(options).toMatchObject({ method: "POST", credentials: "same-origin" });
    expect(options.headers).not.toHaveProperty("Authorization");
    expect(JSON.parse(options.body as string)).toEqual({
      username: "owner",
      password: "secret",
    });
    const [, workspaceOptions] = fetchMock.mock.calls.find(
      ([calledUrl]) => calledUrl === "/api/v1/areas",
    ) as [string, RequestInit];
    expect(workspaceOptions).toMatchObject({ credentials: "same-origin" });
    expect(workspaceOptions.headers).not.toHaveProperty("Authorization");
  });

  it("uses a generic safe error for failed login and clears the password", async () => {
    mockFetch((url) =>
      response(url === "/api/v1/auth/login" ? { detail: "Unauthorized" } : { authenticated: false }, url === "/api/v1/auth/login" ? 401 : 200),
    );
    render(<App />);
    await screen.findByRole("heading", { name: "Sign in" });
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "owner" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong" } });
    fireEvent.submit(screen.getByRole("form", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to sign in. Check your username and password.");
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("returns cleanly to login and clears secrets when a protected request returns 401", async () => {
    const fetchMock = authenticatedWorkspaceFetch({ "/api/v1/areas": { detail: "Unauthorized" } });
    fetchMock.mockImplementation((url: string) =>
      Promise.resolve(response(url === "/api/v1/areas" ? { detail: "Unauthorized" } : {
        "/api/v1/auth/session": {
          authenticated: true,
          user: { id: "owner-id", username: "owner" },
        },
        "/api/v1/projects": [], "/api/v1/tasks": [], "/api/v1/inbox": [], "/api/v1/knowledge": { results: [] },
        "/api/v1/context/today": { now: "now", task_counts: {}, active_project_count: 0 },
      }[url] ?? {}, url === "/api/v1/areas" ? 401 : 200)),
    );
    render(<App />);
    await screen.findByRole("button", { name: "Refresh workspace" });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("logs out, clears workspace state, and returns to the login form", async () => {
    const fetchMock = authenticatedWorkspaceFetch();
    render(<App />);
    await screen.findByRole("button", { name: "Logout" });
    fireEvent.click(screen.getByRole("button", { name: "Logout" }));

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    const [, options] = fetchMock.mock.calls.find(
      ([url]) => url === "/api/v1/auth/logout",
    ) as [string, RequestInit];
    expect(options).toMatchObject({ method: "POST", credentials: "same-origin" });
    expect(options.headers).not.toHaveProperty("Authorization");
  });
});

describe("App workspace", () => {
  it("puts daily capture, work, inbox review, and planning in the primary flow", async () => {
    await renderAuthenticatedApp();
    expect(screen.getByRole("heading", { name: "Your work queue" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Planning recommendations" })).toBeInTheDocument();
  });

  it("separates daily work from lower-frequency administration", async () => {
    await renderAuthenticatedApp();
    fireEvent.click(screen.getByRole("tab", { name: "Administration" }));
    expect(screen.getByRole("heading", { name: "Import Mem export" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Quick capture" })).not.toBeInTheDocument();
  });

  it("surfaces planning health after refresh", async () => {
    await renderAuthenticatedApp({
      "/api/v1/projects": [{ id: "project-1", title: "Launch", status: "ACTIVE" }],
      "/api/v1/tasks": [{ id: "task-1", title: "Await client", status: "WAITING", project_id: "project-1" }],
      "/api/v1/context/today": { now: "2026-08-25T12:00:00+00:00", task_counts: { WAITING: 1 }, active_project_count: 1 },
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Waiting and blocked tasks" })).getByRole("listitem")).toHaveTextContent("Await client"));
    expect(within(screen.getByRole("list", { name: "Project health" })).getByRole("listitem")).toHaveTextContent("Launch needs a next action.");
  });

  it("lists notes in the index and opens one in the note pane", async () => {
    await renderAuthenticatedApp({
      "/api/v1/knowledge": {
        results: [
          { id: "document-1", title: "Q3 Planning Notes", updated_at: "2026-08-27T00:00:00+00:00" },
          { id: "document-2", title: null, updated_at: "2026-08-26T00:00:00+00:00" },
        ],
      },
      "/api/v1/knowledge/document-1": {
        id: "document-1",
        title: "Q3 Planning Notes",
        content_markdown: "# Q3 Planning Notes\n\nThe retention target was 88%.",
        tags: ["planning"],
      },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));

    const index = await screen.findByRole("list", { name: "Note index" });
    expect(within(index).getByText("Q3 Planning Notes")).toBeInTheDocument();
    expect(within(index).getByText("Untitled note")).toBeInTheDocument();

    fireEvent.click(within(index).getByText("Q3 Planning Notes"));

    await waitFor(() =>
      expect(screen.getByLabelText("Note title")).toHaveValue("Q3 Planning Notes"),
    );
    expect(screen.getByLabelText("Note")).toHaveValue(
      "# Q3 Planning Notes\n\nThe retention target was 88%.",
    );
    expect(screen.getByLabelText("Tags")).toHaveValue("planning");
  });

  it("opens a blank note on creation and saves it as a new document", async () => {
    const fetchMock = await renderAuthenticatedApp();
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));
    fireEvent.click(await screen.findByRole("button", { name: "New note" }));

    expect(screen.getByLabelText("Note title")).toHaveValue("");
    expect(screen.getByLabelText("Note")).toHaveValue("");

    fireEvent.change(screen.getByLabelText("Note title"), {
      target: { value: "Fresh thought" },
    });
    fireEvent.change(screen.getByLabelText("Note"), {
      target: { value: "# Fresh thought\n\nBody." },
    });
    fireEvent.change(screen.getByLabelText("Tags"), {
      target: { value: "Work, Reference" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));

    await waitFor(() =>
      expect(requestFor(fetchMock, "/api/v1/knowledge", "POST")).toBeDefined(),
    );
    const [, options] = requestFor(fetchMock, "/api/v1/knowledge", "POST")!;
    expect(JSON.parse((options as RequestInit).body as string)).toMatchObject({
      title: "Fresh thought",
      content_markdown: "# Fresh thought\n\nBody.",
      tags: ["work", "reference"],
    });
  });

  it("saves an edit to an existing note through a partial update", async () => {
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/knowledge": {
        results: [
          { id: "document-1", title: "Q3 Planning Notes", updated_at: "2026-08-27T00:00:00+00:00" },
        ],
      },
      "/api/v1/knowledge/document-1": {
        id: "document-1",
        title: "Q3 Planning Notes",
        content_markdown: "# Q3 Planning Notes\n\nOriginal body.",
        tags: ["planning"],
      },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));
    const index = await screen.findByRole("list", { name: "Note index" });
    fireEvent.click(within(index).getByText("Q3 Planning Notes"));
    await waitFor(() =>
      expect(screen.getByLabelText("Note title")).toHaveValue("Q3 Planning Notes"),
    );

    fireEvent.change(screen.getByLabelText("Note"), {
      target: { value: "# Q3 Planning Notes\n\nCorrected body." },
    });
    fireEvent.change(screen.getByLabelText("Tags"), {
      target: { value: "planning, work" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));

    await waitFor(() =>
      expect(
        requestFor(fetchMock, "/api/v1/knowledge/document-1", "PATCH"),
      ).toBeDefined(),
    );
    const [, options] = requestFor(
      fetchMock,
      "/api/v1/knowledge/document-1",
      "PATCH",
    )!;
    expect(JSON.parse((options as RequestInit).body as string)).toMatchObject({
      content_markdown: "# Q3 Planning Notes\n\nCorrected body.",
    });
    const [, tagOptions] = requestFor(
      fetchMock,
      "/api/v1/knowledge/document-1/tags",
      "PUT",
    )!;
    expect(JSON.parse((tagOptions as RequestInit).body as string)).toEqual({
      tags: ["planning", "work"],
    });
  });

  it("filters the note index to search hits with highlighted excerpts", async () => {
    await renderAuthenticatedApp({
      "/api/v1/knowledge": {
        results: [
          { id: "document-1", title: "Q3 Planning Notes", updated_at: "2026-08-27T00:00:00+00:00" },
          { id: "document-9", title: "Unrelated", updated_at: "2026-08-20T00:00:00+00:00" },
        ],
      },
      "/api/v1/knowledge/search": {
        mode: "lexical",
        results: [
          {
            document_id: "document-1",
            title: "Q3 Planning Notes",
            score: 0.82,
            match_type: "lexical",
            matches: [
              {
                chunk_id: "chunk-1",
                score: 0.82,
                match_type: "lexical",
                snippet: "…the retention target was 88%…",
                highlights: [[5, 14]],
                citation: { source_system: "mem", source_url: null, start_offset: 0, end_offset: 30 },
              },
              {
                chunk_id: "chunk-2",
                score: 0.4,
                match_type: "lexical",
                snippet: "…retention risk in the senior band…",
                highlights: [[1, 10]],
                citation: { source_system: "mem", source_url: null, start_offset: 30, end_offset: 64 },
              },
            ],
          },
        ],
      },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));
    await screen.findByRole("list", { name: "Note index" });
    fireEvent.change(screen.getByLabelText("What are you looking for?"), {
      target: { value: "retention" },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Search knowledge" }));

    await waitFor(() =>
      expect(screen.queryByText("Unrelated")).not.toBeInTheDocument(),
    );
    const index = screen.getByRole("list", { name: "Note index" });
    expect(within(index).getAllByRole("mark")[0]).toHaveTextContent("retention");
    expect(within(index).getByText("2 matches")).toBeInTheDocument();
  });

  it("distinguishes a search with no matches from an index that was never searched", async () => {
    await renderAuthenticatedApp({
      "/api/v1/knowledge/search": { mode: "lexical", results: [] },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));
    expect(screen.queryByText(/no notes matched/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("What are you looking for?"), {
      target: { value: "retention" },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Search knowledge" }));

    expect(await screen.findByText(/no notes matched .retention./i)).toBeInTheDocument();
  });

  it("opens an individual task with its notes, schedule, priority, and tags", async () => {
    await renderAuthenticatedApp({
      "/api/v1/tasks": [
        {
          id: "task-1",
          title: "Draft Q3 review",
          status: "READY",
          project_id: null,
          tags: ["deep work"],
        },
      ],
      "/api/v1/tasks/task-1": {
        id: "task-1",
        title: "Draft Q3 review",
        description: "Pull the retention numbers first.",
        status: "READY",
        due_at: "2026-09-04T17:00:00+00:00",
        estimated_minutes: 90,
        importance: 75,
        urgency: 50,
        tags: ["deep work"],
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));

    const index = await screen.findByRole("list", { name: "Task index" });
    fireEvent.click(within(index).getByText("Draft Q3 review"));

    await waitFor(() =>
      expect(screen.getByLabelText("Task notes")).toHaveValue(
        "Pull the retention numbers first.",
      ),
    );
    expect(screen.getByLabelText("Due date")).toHaveValue("2026-09-04");
    expect(screen.getByLabelText("Estimated minutes")).toHaveValue(90);
    expect(screen.getByLabelText("Importance")).toHaveValue("75");
    expect(screen.getByLabelText("Tags")).toHaveValue("deep work");
  });

  it("saves task attribute edits and replaces the tag set", async () => {
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/tasks": [
        { id: "task-1", title: "Draft Q3 review", status: "READY", project_id: null, tags: [] },
      ],
      "/api/v1/tasks/task-1": {
        id: "task-1",
        title: "Draft Q3 review",
        description: null,
        status: "READY",
        due_at: null,
        estimated_minutes: null,
        importance: 50,
        urgency: 50,
        tags: [],
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
    const index = await screen.findByRole("list", { name: "Task index" });
    fireEvent.click(within(index).getByText("Draft Q3 review"));
    await waitFor(() =>
      expect(screen.getByLabelText("Task notes")).toBeInTheDocument(),
    );

    fireEvent.change(screen.getByLabelText("Task notes"), {
      target: { value: "Start with retention." },
    });
    fireEvent.change(screen.getByLabelText("Due date"), {
      target: { value: "2026-09-04" },
    });
    fireEvent.change(screen.getByLabelText("Importance"), {
      target: { value: "95" },
    });
    fireEvent.change(screen.getByLabelText("Tags"), {
      target: { value: "deep work, focus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save task" }));

    await waitFor(() =>
      expect(requestFor(fetchMock, "/api/v1/tasks/task-1", "PATCH")).toBeDefined(),
    );
    const [, patch] = requestFor(fetchMock, "/api/v1/tasks/task-1", "PATCH")!;
    expect(JSON.parse((patch as RequestInit).body as string)).toMatchObject({
      description: "Start with retention.",
      due_at: "2026-09-04T00:00:00.000Z",
      importance: 95,
    });
    const [, tagPut] = requestFor(fetchMock, "/api/v1/tasks/task-1/tags", "PUT")!;
    expect(JSON.parse((tagPut as RequestInit).body as string)).toEqual({
      tags: ["deep work", "focus"],
    });
  });

  it("turns an inbox capture into a task instead of leaving it stranded", async () => {
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/inbox": [
        { id: "inbox-1", captured_text: "Book the venue deposit", status: "UNPROCESSED" },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));

    const capture = await screen.findByText("Book the venue deposit");
    const row = capture.closest("li") as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Turn into task" }));

    await waitFor(() =>
      expect(
        requestFor(fetchMock, "/api/v1/inbox/inbox-1/convert", "POST"),
      ).toBeDefined(),
    );
  });

  it("creates a task from the Tasks tab with its attributes and tags", async () => {
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/projects": [{ id: "project-1", title: "Launch", status: "ACTIVE" }],
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
    fireEvent.click(await screen.findByRole("button", { name: "New task" }));

    expect(screen.getByLabelText("Task title")).toHaveValue("");

    fireEvent.change(screen.getByLabelText("Task title"), {
      target: { value: "Book the venue" },
    });
    fireEvent.change(screen.getByLabelText("Task notes"), {
      target: { value: "Deposit is due first." },
    });
    fireEvent.change(screen.getByLabelText("Urgency"), {
      target: { value: "95" },
    });
    fireEvent.change(screen.getByLabelText("Tags"), {
      target: { value: "errand" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save task" }));

    await waitFor(() =>
      expect(requestFor(fetchMock, "/api/v1/tasks", "POST")).toBeDefined(),
    );
    const [, options] = requestFor(fetchMock, "/api/v1/tasks", "POST")!;
    expect(JSON.parse((options as RequestInit).body as string)).toMatchObject({
      title: "Book the venue",
      description: "Deposit is due first.",
      urgency: 95,
      tags: ["errand"],
    });
  });

  it("refuses to save a task with no title", async () => {
    const fetchMock = await renderAuthenticatedApp();
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
    fireEvent.click(await screen.findByRole("button", { name: "New task" }));
    fireEvent.click(screen.getByRole("button", { name: "Save task" }));

    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(/needs a title/i),
    );
    expect(requestFor(fetchMock, "/api/v1/tasks", "POST")).toBeUndefined();
  });

  it("renames an existing task through the detail pane", async () => {
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/tasks": [
        { id: "task-1", title: "Draft Q3 review", status: "READY", project_id: null, tags: [] },
      ],
      "/api/v1/tasks/task-1": {
        id: "task-1",
        title: "Draft Q3 review",
        description: null,
        status: "READY",
        due_at: null,
        estimated_minutes: null,
        importance: 50,
        urgency: 50,
        tags: [],
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
    const index = await screen.findByRole("list", { name: "Task index" });
    fireEvent.click(within(index).getByText("Draft Q3 review"));
    await waitFor(() =>
      expect(screen.getByLabelText("Task title")).toHaveValue("Draft Q3 review"),
    );

    fireEvent.change(screen.getByLabelText("Task title"), {
      target: { value: "Draft Q3 retention review" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save task" }));

    await waitFor(() =>
      expect(requestFor(fetchMock, "/api/v1/tasks/task-1", "PATCH")).toBeDefined(),
    );
    const [, patch] = requestFor(fetchMock, "/api/v1/tasks/task-1", "PATCH")!;
    expect(JSON.parse((patch as RequestInit).body as string)).toMatchObject({
      title: "Draft Q3 retention review",
    });
  });

  it("retains knowledge and administration boundaries without browser credential inputs", async () => {
    await renderAuthenticatedApp();
    fireEvent.click(screen.getByRole("tab", { name: "Knowledge" }));
    expect(screen.getByLabelText("Knowledge retrieval mode")).toBeInTheDocument();
    expect(screen.queryByLabelText(/api.*token|provider.*key/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Administration" }));
    expect(screen.getByLabelText("Mem export path")).toBeInTheDocument();
    expect(screen.queryByLabelText(/upload/i)).not.toBeInTheDocument();
  });
});

describe("Relationships", () => {
  const priya = {
    id: "person-1",
    display_name: "Priya Raman",
    relationship_kind: "BUSINESS",
    organization: "Northwind Health",
    job_title: "VP Operations",
    email: "priya@northwind.example",
    phone: "+15550100",
    notes: "Met at the ops summit",
  };

  it("lists people and opens a full relationship context", async () => {
    await renderAuthenticatedApp({
      "/api/v1/people": [priya],
      "/api/v1/people/person-1": {
        person: priya,
        tasks: [{ id: "task-1", title: "Chase signature", status: "READY", project_id: null }],
        waiting_for_tasks: [],
        projects: [{ id: "project-1", title: "Northwind rollout", status: "ACTIVE" }],
        waiting_for_task_count: 0,
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Relationships" }));

    const index = await screen.findByRole("list", { name: "People index" });
    expect(await within(index).findByText("Priya Raman")).toBeInTheDocument();
    expect(within(index).getByText("Northwind Health")).toBeInTheDocument();

    fireEvent.click(within(index).getByText("Priya Raman"));

    await waitFor(() =>
      expect(screen.getByLabelText("Name")).toHaveValue("Priya Raman"),
    );
    expect(screen.getByLabelText("Relationship type")).toHaveValue("BUSINESS");
    expect(screen.getByLabelText("Company")).toHaveValue("Northwind Health");
    expect(screen.getByLabelText("Email")).toHaveValue("priya@northwind.example");
    expect(screen.getByLabelText("Phone")).toHaveValue("+15550100");
    expect(
      within(screen.getByRole("list", { name: "Tasks linked to this person" })).getByText(
        "Chase signature",
      ),
    ).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Projects linked to this person" })).getByText(
        /Northwind rollout/,
      ),
    ).toBeInTheDocument();
  });

  it("creates a person through the relationships pane", async () => {
    const fetchMock = await renderAuthenticatedApp();
    fireEvent.click(screen.getByRole("tab", { name: "Relationships" }));
    fireEvent.click(await screen.findByRole("button", { name: "New person" }));

    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Dana Wu" } });
    fireEvent.change(screen.getByLabelText("Relationship type"), {
      target: { value: "BUSINESS" },
    });
    expect(screen.getByLabelText("Company")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Company"), {
      target: { value: "Acme Care" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save person" }));

    await waitFor(() =>
      expect(requestFor(fetchMock, "/api/v1/people", "POST")).toBeDefined(),
    );
    const [, options] = requestFor(fetchMock, "/api/v1/people", "POST")!;
    expect(JSON.parse((options as RequestInit).body as string)).toMatchObject({
      display_name: "Dana Wu",
      relationship_kind: "BUSINESS",
      organization: "Acme Care",
    });
  });

  it("shows person names beside tasks in the work queue", async () => {
    await renderAuthenticatedApp({
      "/api/v1/tasks": [
        {
          id: "task-1",
          title: "Chase signature",
          status: "READY",
          project_id: null,
          people: [priya],
        },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    const queue = screen.getByRole("list", { name: "Tasks" });
    expect(await within(queue).findByText("Chase signature")).toBeInTheDocument();
    expect(within(queue).getByText("Priya Raman")).toBeInTheDocument();
  });

  it("links a person to a task and sets the waiting pointer", async () => {
    const taskWithoutPeople = {
      id: "task-1",
      title: "Chase signature",
      status: "READY",
      project_id: null,
      people: [],
      tags: [],
    };
    const fetchMock = await renderAuthenticatedApp({
      "/api/v1/people": [priya],
      "/api/v1/tasks": [taskWithoutPeople],
      "/api/v1/tasks/task-1": () => response(taskWithoutPeople),
    });
    fireEvent.click(screen.getByRole("button", { name: "Refresh workspace" }));
    fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
    const index = await screen.findByRole("list", { name: "Task index" });
    fireEvent.click(await within(index).findByText("Chase signature"));

    await waitFor(() =>
      expect(screen.getByLabelText("Task title")).toHaveValue("Chase signature"),
    );

    fireEvent.click(screen.getByLabelText(/Priya Raman/));
    fireEvent.change(screen.getByLabelText("Waiting for person"), {
      target: { value: "person-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save task" }));

    await waitFor(() =>
      expect(
        requestFor(fetchMock, "/api/v1/tasks/task-1/people", "PUT"),
      ).toBeDefined(),
    );
    const [, peopleOptions] = requestFor(fetchMock, "/api/v1/tasks/task-1/people", "PUT")!;
    expect(JSON.parse((peopleOptions as RequestInit).body as string)).toEqual({
      person_ids: ["person-1"],
    });
    const [, patchOptions] = requestFor(fetchMock, "/api/v1/tasks/task-1", "PATCH")!;
    expect(JSON.parse((patchOptions as RequestInit).body as string)).toMatchObject({
      waiting_for_person_id: "person-1",
    });
  });
});
