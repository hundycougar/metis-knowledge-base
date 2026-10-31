import { FormEvent, ReactNode, useEffect, useRef, useState } from "react";

type Area = { id: string; name: string };
type Project = { id: string; title: string; status: string };
type Person = {
  id: string;
  display_name: string;
  relationship_kind: string;
  organization: string | null;
  job_title: string | null;
  email: string | null;
  phone: string | null;
  notes: string | null;
};
type PersonContext = {
  person: Person;
  tasks: Task[];
  waiting_for_tasks: Task[];
  projects: Project[];
  waiting_for_task_count: number;
};
type Task = {
  id: string;
  title: string;
  status: string;
  project_id: string | null;
  tags?: string[];
  people?: Person[];
};
type TaskDetail = Task & {
  description: string | null;
  due_at: string | null;
  estimated_minutes: number | null;
  importance: number;
  urgency: number;
  tags: string[];
  waiting_for_person?: Person | null;
};
type InboxItem = { id: string; captured_text: string; status: string };
type ImportRun = {
  id: string;
  status: string;
  items_seen: number;
  items_created: number;
  items_updated: number;
  items_skipped: number;
  items_failed: number;
};
type KnowledgeSearchMode = "lexical" | "semantic" | "hybrid";
type WorkspaceView = "today" | "tasks" | "relationships" | "knowledge" | "admin";
type KnowledgeMatchType = "lexical" | "semantic";
type KnowledgeMatch = {
  chunk_id: string;
  score: number;
  match_type: KnowledgeMatchType;
  snippet: string;
  highlights: [number, number][];
  citation: {
    source_system: string | null;
    source_url: string | null;
    start_offset: number;
    end_offset: number;
  };
};
type KnowledgeSearchResult = {
  document_id: string;
  title: string | null;
  score: number;
  match_type: KnowledgeMatchType;
  matches: KnowledgeMatch[];
};
type KnowledgeDocument = {
  id: string;
  title: string | null;
  content_markdown: string;
  tags?: string[];
};
type NoteSummary = {
  id: string;
  title: string | null;
  updated_at: string;
  tags?: string[];
};

type PriorityRecommendation = {
  task_id: string;
  title?: string;
  score: number;
  factors: Record<string, number>;
  explanation: string;
};
type PriorityResponse = {
  context: { now: string; available_minutes: number; energy_level: string };
  recommendations: PriorityRecommendation[];
};
type TodayContext = {
  now: string;
  task_counts: Record<string, number>;
  active_project_count: number;
};

type AuthSession = {
  authenticated: true;
  user: { id: string; username: string };
};

const apiBaseUrl = "/api/v1";

/** Importance and urgency stay 0-100 for the ranking engine; these are readable entry points. */
const PRIORITY_PRESETS = [
  { label: "Low", value: 20 },
  { label: "Normal", value: 50 },
  { label: "High", value: 75 },
  { label: "Critical", value: 95 },
];

function presetValueFor(stored: number): number {
  return PRIORITY_PRESETS.reduce((closest, preset) =>
    Math.abs(preset.value - stored) < Math.abs(closest.value - stored) ? preset : closest,
  ).value;
}

function dueDateInputValue(dueAt: string | null): string {
  return dueAt ? dueAt.slice(0, 10) : "";
}

class AuthenticationError extends Error {}

async function apiRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    ...options,
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });
  if (response.status === 401) throw new AuthenticationError();
  if (!response.ok) throw new Error("The request could not be completed.");
  return (await response.json()) as T;
}

/** Lexical rank scores are unbounded, so only semantic cosine similarity is shown as a share. */
function matchStrength(result: KnowledgeSearchResult): string {
  return result.match_type === "semantic"
    ? `${Math.round(result.score * 100)}% semantic match`
    : "lexical match";
}

function SnippetText({
  snippet,
  highlights,
}: Pick<KnowledgeMatch, "snippet" | "highlights">) {
  const segments: ReactNode[] = [];
  let cursor = 0;
  highlights.forEach(([start, end], index) => {
    if (start > cursor) segments.push(snippet.slice(cursor, start));
    segments.push(<mark key={index}>{snippet.slice(start, end)}</mark>);
    cursor = end;
  });
  segments.push(snippet.slice(cursor));
  return <>{segments}</>;
}

export default function App() {
  const [authenticatedUsername, setAuthenticatedUsername] = useState<
    string | null
  >(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [activeView, setActiveView] = useState<WorkspaceView>("today");
  const [areaName, setAreaName] = useState("");
  const [projectTitle, setProjectTitle] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskProjectId, setTaskProjectId] = useState("");
  const [dependencyTaskId, setDependencyTaskId] = useState("");
  const [dependencyTargetId, setDependencyTargetId] = useState("");
  const [inboxText, setInboxText] = useState("");
  const [knowledgeQuery, setKnowledgeQuery] = useState("");
  const [knowledgeSearchMode, setKnowledgeSearchMode] =
    useState<KnowledgeSearchMode>("lexical");
  const [knowledgeResults, setKnowledgeResults] = useState<
    KnowledgeSearchResult[]
  >([]);
  const [searchedQuery, setSearchedQuery] = useState("");
  const [notes, setNotes] = useState<NoteSummary[]>([]);
  const [selectedNoteId, setSelectedNoteId] = useState<string | null>(null);
  const [noteOpen, setNoteOpen] = useState(false);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftMarkdown, setDraftMarkdown] = useState("");
  const [draftTags, setDraftTags] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const noteTitleRef = useRef<HTMLInputElement | null>(null);
  const [memExportPath, setMemExportPath] = useState("");
  const [latestImport, setLatestImport] = useState<ImportRun | null>(null);
  const [areas, setAreas] = useState<Area[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [inboxItems, setInboxItems] = useState<InboxItem[]>([]);
  const [availableMinutes, setAvailableMinutes] = useState("45");
  const [energyLevel, setEnergyLevel] = useState("MEDIUM");
  const [priorityRecommendations, setPriorityRecommendations] = useState<
    PriorityRecommendation[]
  >([]);
  const [todayContext, setTodayContext] = useState<TodayContext | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskDetail | null>(null);
  const [creatingTask, setCreatingTask] = useState(false);
  const [taskDetailTitle, setTaskDetailTitle] = useState("");
  const [taskDetailProjectId, setTaskDetailProjectId] = useState("");
  const [taskNotes, setTaskNotes] = useState("");
  const [taskDueDate, setTaskDueDate] = useState("");
  const [taskEstimate, setTaskEstimate] = useState("");
  const [taskImportance, setTaskImportance] = useState(50);
  const [taskUrgency, setTaskUrgency] = useState(50);
  const [taskTags, setTaskTags] = useState("");
  const [taskPeopleIds, setTaskPeopleIds] = useState<string[]>([]);
  const [taskWaitingForPerson, setTaskWaitingForPerson] = useState("");
  const [savingTask, setSavingTask] = useState(false);
  const [people, setPeople] = useState<Person[]>([]);
  const [personQuery, setPersonQuery] = useState("");
  const [selectedPersonId, setSelectedPersonId] = useState<string | null>(null);
  const [personContext, setPersonContext] = useState<PersonContext | null>(null);
  const [personOpen, setPersonOpen] = useState(false);
  const [creatingPerson, setCreatingPerson] = useState(false);
  const [draftPersonName, setDraftPersonName] = useState("");
  const [draftPersonKind, setDraftPersonKind] = useState("PERSONAL");
  const [draftPersonOrganization, setDraftPersonOrganization] = useState("");
  const [draftPersonEmail, setDraftPersonEmail] = useState("");
  const [draftPersonPhone, setDraftPersonPhone] = useState("");
  const [draftPersonNotes, setDraftPersonNotes] = useState("");
  const [savingPerson, setSavingPerson] = useState(false);
  const [message, setMessage] = useState("");

  function clearWorkspace() {
    setAreas([]);
    setProjects([]);
    setTasks([]);
    setInboxItems([]);
    setPeople([]);
    setSelectedPersonId(null);
    setPersonContext(null);
    setPersonOpen(false);
    setTodayContext(null);
    setPriorityRecommendations([]);
    setKnowledgeResults([]);
    setSelectedTask(null);
    setCreatingTask(false);
    setSearchedQuery("");
    setNotes([]);
    setSelectedNoteId(null);
    setNoteOpen(false);
    setDraftTitle("");
    setDraftMarkdown("");
    setDraftTags("");
    setLatestImport(null);
  }

  function returnToLogin() {
    setAuthenticatedUsername(null);
    setPassword("");
    clearWorkspace();
  }

  async function request<T>(path: string, options?: RequestInit): Promise<T> {
    try {
      return await apiRequest<T>(path, options);
    } catch (error) {
      if (error instanceof AuthenticationError) returnToLogin();
      throw error;
    }
  }

  useEffect(() => {
    if (noteOpen && !selectedNoteId) noteTitleRef.current?.focus();
  }, [noteOpen, selectedNoteId]);

  useEffect(() => {
    if (activeView !== "knowledge" || !authenticatedUsername) return;
    let active = true;
    apiRequest<{ results: NoteSummary[] }>("/knowledge")
      .then((response) => {
        if (active) setNotes(response.results);
      })
      .catch(() => {
        if (active) setMessage("Unable to load the note index.");
      });
    return () => {
      active = false;
    };
  }, [activeView, authenticatedUsername]);

  useEffect(() => {
    let active = true;

    async function loadSession() {
      try {
        const session = await apiRequest<AuthSession>("/auth/session");
        if (active && session.authenticated) {
          setAuthenticatedUsername(session.user.username);
          setMessage("Signed in.");
        }
      } catch {
        // Safe session failures are presented as unauthenticated.
      } finally {
        if (active) setSessionLoading(false);
      }
    }

    void loadSession();
    return () => {
      active = false;
    };
  }, []);

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoginError("");
    const submittedPassword = password;
    setPassword("");
    try {
      const session = await apiRequest<AuthSession>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password: submittedPassword }),
      });
      setAuthenticatedUsername(session.user.username);
      setMessage("Signed in.");
      await refreshWorkspace();
    } catch {
      returnToLogin();
      setLoginError("Unable to sign in. Check your username and password.");
    }
  }

  async function logout() {
    try {
      await apiRequest<{ status: string }>("/auth/logout", { method: "POST" });
    } catch {
      // Stop presenting the workspace even if the logout request failed.
    } finally {
      returnToLogin();
      setMessage("Signed out.");
    }
  }

  async function refreshWorkspace() {
    try {
      const [
        nextAreas,
        nextProjects,
        nextTasks,
        nextInboxItems,
        nextNotes,
        nextTodayContext,
        nextPeople,
      ] = await Promise.all([
        request<Area[]>("/areas"),
        request<Project[]>("/projects"),
        request<Task[]>("/tasks"),
        request<InboxItem[]>("/inbox"),
        request<{ results: NoteSummary[] }>("/knowledge"),
        request<TodayContext>("/context/today"),
        request<Person[]>("/people"),
      ]);
      setAreas(nextAreas);
      setProjects(nextProjects);
      setTasks(nextTasks);
      setInboxItems(nextInboxItems);
      setNotes(nextNotes.results);
      setTodayContext(nextTodayContext);
      setPeople(nextPeople);
      setMessage("Workspace refreshed.");
    } catch {
      setMessage(
        "Unable to refresh. Verify the service status.",
      );
    }
  }

  async function requestPriorityRecommendations(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();
    try {
      const response = await request<PriorityResponse>(
        "/priorities/recommend",
        {
          method: "POST",
          body: JSON.stringify({
            now: new Date().toISOString(),
            available_minutes: Number(availableMinutes),
            energy_level: energyLevel,
            record_snapshot: true,
          }),
        },
      );
      setPriorityRecommendations(response.recommendations);
      setMessage(
        `Recorded ${response.recommendations.length} planning recommendation(s).`,
      );
    } catch {
      setMessage(
        "Unable to create planning recommendations. Verify the planning inputs.",
      );
    }
  }

  async function submitArea(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const area = await request<Area>("/areas", {
        method: "POST",
        body: JSON.stringify({ name: areaName }),
      });
      setAreas((current) => [...current, area]);
      setAreaName("");
      setMessage("Area created.");
    } catch {
      setMessage("Unable to create area.");
    }
  }

  async function submitProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const project = await request<Project>("/projects", {
        method: "POST",
        body: JSON.stringify({ title: projectTitle }),
      });
      setProjects((current) => [...current, project]);
      setProjectTitle("");
      setMessage("Project created.");
    } catch {
      setMessage("Unable to create project.");
    }
  }

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const task = await request<Task>("/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: taskTitle,
          project_id: taskProjectId || null,
        }),
      });
      setTasks((current) => [...current, task]);
      setTaskTitle("");
      setTaskProjectId("");
      setMessage("Task created.");
    } catch {
      setMessage("Unable to create task.");
    }
  }

  async function completeTask(taskId: string) {
    try {
      const task = await request<Task>(`/tasks/${taskId}/complete`, {
        method: "POST",
      });
      setTasks((current) =>
        current.map((item) => (item.id === task.id ? task : item)),
      );
      setMessage("Task completed.");
    } catch {
      setMessage("Unable to complete task.");
    }
  }

  async function submitDependency(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!dependencyTaskId || !dependencyTargetId) {
      setMessage("Select both tasks before adding a dependency.");
      return;
    }
    try {
      await request<{ status: string }>(
        `/tasks/${dependencyTaskId}/dependencies`,
        {
          method: "POST",
          body: JSON.stringify({ depends_on_task_id: dependencyTargetId }),
        },
      );
      setDependencyTaskId("");
      setDependencyTargetId("");
      setMessage("Task dependency added.");
    } catch {
      setMessage("Unable to add task dependency.");
    }
  }

  async function processInboxItem(inboxItemId: string) {
    try {
      const inboxItem = await request<InboxItem>(
        `/inbox/${inboxItemId}/process`,
        {
          method: "POST",
          body: JSON.stringify({ reason: "Reviewed in workspace" }),
        },
      );
      setInboxItems((current) =>
        current.map((item) => (item.id === inboxItem.id ? inboxItem : item)),
      );
      setMessage("Inbox item reviewed.");
    } catch {
      setMessage("Unable to process inbox item.");
    }
  }

  async function submitInbox(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const inboxItem = await request<InboxItem>("/inbox", {
        method: "POST",
        body: JSON.stringify({ captured_text: inboxText }),
      });
      setInboxItems((current) => [...current, inboxItem]);
      setInboxText("");
      setMessage("Inbox item captured.");
    } catch {
      setMessage("Unable to capture inbox item.");
    }
  }

  async function submitMemImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const imported = await request<ImportRun>("/imports", {
        method: "POST",
        body: JSON.stringify({ source_path: memExportPath }),
      });
      setLatestImport(imported);
      setMessage(
        `Mem import completed: ${imported.items_created} created, ${imported.items_updated} updated, ${imported.items_skipped} skipped, ${imported.items_failed} failed.`,
      );
    } catch {
      setMessage(
        "Unable to import the Mem export. Use a path beneath the configured server import root.",
      );
    }
  }

  async function retryMemImport() {
    if (!latestImport) {
      return;
    }
    try {
      const retried = await request<ImportRun>(
        `/imports/${latestImport.id}/retry`,
        {
          method: "POST",
        },
      );
      setLatestImport(retried);
      setMessage(
        `Mem retry completed: ${retried.items_created} created, ${retried.items_updated} updated, ${retried.items_skipped} skipped, ${retried.items_failed} failed.`,
      );
    } catch {
      setMessage(
        "Unable to retry failed Mem notes. Verify the import status.",
      );
    }
  }

  async function loadNotes() {
    try {
      const response = await request<{ results: NoteSummary[] }>("/knowledge");
      setNotes(response.results);
    } catch {
      setMessage("Unable to load the note index. Verify the service status.");
    }
  }

  async function searchKnowledge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const response = await request<{
        mode: string;
        results: KnowledgeSearchResult[];
      }>("/knowledge/search", {
        method: "POST",
        body: JSON.stringify({
          query: knowledgeQuery,
          mode: knowledgeSearchMode,
        }),
      });
      setKnowledgeResults(response.results);
      setSearchedQuery(knowledgeQuery);
      setMessage(
        `Knowledge search completed using ${response.mode} retrieval.`,
      );
    } catch {
      setMessage(
        "Unable to search knowledge. Enter a non-empty query.",
      );
    }
  }

  function clearKnowledgeSearch() {
    setKnowledgeQuery("");
    setSearchedQuery("");
    setKnowledgeResults([]);
  }

  async function selectTask(taskId: string) {
    try {
      const task = await request<TaskDetail>(`/tasks/${taskId}`);
      setSelectedTask(task);
      setCreatingTask(false);
      setTaskDetailTitle(task.title);
      setTaskDetailProjectId(task.project_id ?? "");
      setTaskNotes(task.description ?? "");
      setTaskDueDate(dueDateInputValue(task.due_at));
      setTaskEstimate(
        task.estimated_minutes === null ? "" : String(task.estimated_minutes),
      );
      setTaskImportance(task.importance);
      setTaskUrgency(task.urgency);
      setTaskTags(task.tags.join(", "));
      setTaskPeopleIds((task.people ?? []).map((person) => person.id));
      setTaskWaitingForPerson(task.waiting_for_person?.id ?? "");
    } catch {
      setMessage("Unable to open the task. It may have been archived.");
    }
  }

  function startNewTask() {
    setSelectedTask(null);
    setCreatingTask(true);
    setTaskDetailTitle("");
    setTaskDetailProjectId("");
    setTaskNotes("");
    setTaskDueDate("");
    setTaskEstimate("");
    setTaskImportance(50);
    setTaskUrgency(50);
    setTaskTags("");
    setTaskPeopleIds([]);
    setTaskWaitingForPerson("");
    setMessage("New task started. It is saved only when you save it.");
  }

  async function saveTask() {
    if (!selectedTask && !creatingTask) return;
    if (!taskDetailTitle.trim()) {
      setMessage("A task needs a title before it can be saved.");
      return;
    }
    setSavingTask(true);
    const nextTags = taskTags
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter(Boolean);
    const nextPeople = [...taskPeopleIds].sort();
    const attributes = {
      description: taskNotes || null,
      due_at: taskDueDate ? new Date(`${taskDueDate}T00:00:00Z`).toISOString() : null,
      estimated_minutes: taskEstimate ? Number(taskEstimate) : null,
      importance: taskImportance,
      urgency: taskUrgency,
      waiting_for_person_id: taskWaitingForPerson || null,
    };
    try {
      if (selectedTask) {
        await request<TaskDetail>(`/tasks/${selectedTask.id}`, {
          method: "PATCH",
          body: JSON.stringify({ ...attributes, title: taskDetailTitle }),
        });
        if (nextTags.join(",") !== selectedTask.tags.join(",")) {
          await request<{ tags: string[] }>(`/tasks/${selectedTask.id}/tags`, {
            method: "PUT",
            body: JSON.stringify({ tags: nextTags }),
          });
        }
        const currentPeople = (selectedTask.people ?? [])
          .map((person) => person.id)
          .sort();
        if (nextPeople.join(",") !== currentPeople.join(",")) {
          await request<{ person_ids: string[] }>(`/tasks/${selectedTask.id}/people`, {
            method: "PUT",
            body: JSON.stringify({ person_ids: nextPeople }),
          });
        }
        await refreshWorkspace();
        await selectTask(selectedTask.id);
        setMessage("Task updated.");
      } else {
        const created = await request<Task>("/tasks", {
          method: "POST",
          body: JSON.stringify({
            ...attributes,
            title: taskDetailTitle,
            project_id: taskDetailProjectId || null,
            tags: nextTags,
            person_ids: nextPeople,
          }),
        });
        await refreshWorkspace();
        await selectTask(created.id);
        setMessage(`Task "${created.title}" created.`);
      }
    } catch {
      setMessage("Unable to save the task. Check the values and try again.");
    } finally {
      setSavingTask(false);
    }
  }

  async function selectPerson(personId: string) {
    try {
      const context = await request<PersonContext>(`/people/${personId}`);
      setSelectedPersonId(personId);
      setPersonContext(context);
      setPersonOpen(true);
      setCreatingPerson(false);
      setDraftPersonName(context.person.display_name);
      setDraftPersonKind(context.person.relationship_kind);
      setDraftPersonOrganization(context.person.organization ?? "");
      setDraftPersonEmail(context.person.email ?? "");
      setDraftPersonPhone(context.person.phone ?? "");
      setDraftPersonNotes(context.person.notes ?? "");
    } catch {
      setMessage("Unable to open the person. They may have been archived.");
    }
  }

  function startNewPerson() {
    setSelectedPersonId(null);
    setPersonContext(null);
    setPersonOpen(false);
    setCreatingPerson(true);
    setDraftPersonName("");
    setDraftPersonKind("PERSONAL");
    setDraftPersonOrganization("");
    setDraftPersonEmail("");
    setDraftPersonPhone("");
    setDraftPersonNotes("");
  }

  async function savePerson() {
    if (!draftPersonName.trim()) {
      setMessage("A person needs a name before they can be saved.");
      return;
    }
    setSavingPerson(true);
    const profile = {
      display_name: draftPersonName.trim(),
      relationship_kind: draftPersonKind,
      organization: draftPersonOrganization.trim() || null,
      email: draftPersonEmail.trim() || null,
      phone: draftPersonPhone.trim() || null,
      notes: draftPersonNotes.trim() || null,
    };
    try {
      if (selectedPersonId) {
        await request<Person>(`/people/${selectedPersonId}`, {
          method: "PATCH",
          body: JSON.stringify({ ...profile, reason: "Edited in workspace" }),
        });
        await selectPerson(selectedPersonId);
        setMessage("Relationship updated.");
      } else {
        const created = await request<Person>("/people", {
          method: "POST",
          body: JSON.stringify(profile),
        });
        await refreshWorkspace();
        await selectPerson(created.id);
        setMessage(`${created.display_name} added.`);
      }
      const nextList = await request<Person[]>("/people");
      setPeople(nextList);
    } catch {
      setMessage("Unable to save the relationship. Check the values and try again.");
    } finally {
      setSavingPerson(false);
    }
  }

  async function searchPeople(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = personQuery.trim();
    if (!query) {
      const all = await request<Person[]>("/people");
      setPeople(all);
      return;
    }
    try {
      const found = await request<{ results: Person[] }>(
        `/people/search?q=${encodeURIComponent(query)}`,
      );
      setPeople(found.results);
    } catch {
      setMessage("Unable to search people.");
    }
  }

  function toggleTaskPerson(personId: string) {
    setTaskPeopleIds((current) =>
      current.includes(personId)
        ? current.filter((id) => id !== personId)
        : [...current, personId],
    );
  }

  async function convertInboxItem(inboxItemId: string) {
    try {
      const task = await request<Task>(`/inbox/${inboxItemId}/convert`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      await refreshWorkspace();
      setMessage(`Captured thought is now the task "${task.title}".`);
    } catch {
      setMessage("Unable to turn that capture into a task.");
    }
  }

  async function selectNote(documentId: string) {
    try {
      const document = await request<KnowledgeDocument>(
        `/knowledge/${documentId}`,
      );
      setSelectedNoteId(document.id);
      setDraftTitle(document.title ?? "");
      setDraftMarkdown(document.content_markdown);
      setDraftTags((document.tags ?? []).join(", "));
      setNoteOpen(true);
    } catch {
      setMessage("Unable to open the note. It may have been archived.");
    }
  }

  function startNewNote() {
    setSelectedNoteId(null);
    setDraftTitle("");
    setDraftMarkdown("");
    setDraftTags("");
    setNoteOpen(true);
    setMessage("New note started. It is saved only when you save it.");
  }

  async function saveNote() {
    if (!draftMarkdown.trim()) {
      setMessage("A note needs Markdown content before it can be saved.");
      return;
    }
    setSavingNote(true);
    const nextTags = draftTags
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter(Boolean);
    try {
      if (selectedNoteId) {
        await request<KnowledgeDocument>(`/knowledge/${selectedNoteId}`, {
          method: "PATCH",
          body: JSON.stringify({
            title: draftTitle || null,
            content_markdown: draftMarkdown,
          }),
        });
        await request<{ tags: string[] }>(`/knowledge/${selectedNoteId}/tags`, {
          method: "PUT",
          body: JSON.stringify({ tags: nextTags }),
        });
        setMessage(
          "Note updated. Re-index it to refresh semantic retrieval for the new text.",
        );
      } else {
        const created = await request<{ id: string }>("/knowledge", {
          method: "POST",
          body: JSON.stringify({
            title: draftTitle || null,
            content_markdown: draftMarkdown,
            tags: nextTags,
          }),
        });
        setSelectedNoteId(created.id);
        setMessage(
          "Note saved. Index it for semantic retrieval when an approved provider key is configured.",
        );
      }
      await loadNotes();
    } catch {
      setMessage("Unable to save the note. Verify the Markdown source.");
    } finally {
      setSavingNote(false);
    }
  }

  async function indexNote() {
    if (!selectedNoteId) return;
    try {
      const response = await request<{
        embedded_chunks: number;
        model: string;
      }>(`/knowledge/${selectedNoteId}/index`, { method: "POST" });
      setMessage(
        `Indexed ${response.embedded_chunks} chunk(s) with ${response.model}.`,
      );
    } catch {
      setMessage(
        "Semantic indexing is unavailable. Verify the approved provider configuration and try again.",
      );
    }
  }

  if (sessionLoading) {
    return (
      <main>
        <p role="status" className="status-message">
          Checking session…
        </p>
      </main>
    );
  }

  if (!authenticatedUsername) {
    return (
      <main className="login-shell">
        <section className="login-panel" aria-labelledby="login-heading">
          <p className="eyebrow">Personal Assistant Harness</p>
          <h1 id="login-heading">Sign in</h1>
          <p>Sign in to access your personal workspace.</p>
          <form aria-label="Sign in" onSubmit={submitLogin}>
            <label htmlFor="username">Username</label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              autoFocus
              required
            />
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
            {loginError && <p role="alert">{loginError}</p>}
            <button className="primary-action" type="submit">
              Sign in
            </button>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main>
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            P
          </span>
          <div>
            <h1>Personal Assistant Harness</h1>
            <p>Your personal operating system</p>
          </div>
        </div>
        <nav
          aria-label="Workspace sections"
          className="section-nav"
          role="tablist"
        >
          <button
            aria-controls="today-view"
            aria-selected={activeView === "today"}
            id="today-tab"
            onClick={() => setActiveView("today")}
            role="tab"
            type="button"
          >
            Today
          </button>
          <button
            aria-controls="tasks-view"
            aria-selected={activeView === "tasks"}
            id="tasks-tab"
            onClick={() => setActiveView("tasks")}
            role="tab"
            type="button"
          >
            Tasks
          </button>
          <button
            aria-controls="relationships-view"
            aria-selected={activeView === "relationships"}
            id="relationships-tab"
            onClick={() => setActiveView("relationships")}
            role="tab"
            type="button"
          >
            Relationships
          </button>
          <button
            aria-controls="knowledge-view"
            aria-selected={activeView === "knowledge"}
            id="knowledge-tab"
            onClick={() => setActiveView("knowledge")}
            role="tab"
            type="button"
          >
            Knowledge
          </button>
          <button
            aria-controls="admin-view"
            aria-selected={activeView === "admin"}
            id="admin-tab"
            onClick={() => setActiveView("admin")}
            role="tab"
            type="button"
          >
            Administration
          </button>
        </nav>
        <section aria-label="Authentication" className="auth-bar">
          <span>Signed in as {authenticatedUsername}</span>
          <button
            className="primary-action"
            type="button"
            onClick={refreshWorkspace}
          >
            Refresh workspace
          </button>
          <button type="button" onClick={logout}>
            Logout
          </button>
        </section>
      </header>
      <p role="status" className="status-message">
        {message}
      </p>
      <div className="workspace">
        {activeView === "today" && (
          <div
            id="today-view"
            role="tabpanel"
            aria-labelledby="today-tab"
            className="daily-workspace"
          >
            <div className="daily-main">
              <section
                id="today"
                className="today-panel"
                aria-labelledby="today-heading"
              >
                <p className="eyebrow">Daily command center</p>
                <h2 id="today-heading">Focus on what moves today forward.</h2>
                <p>
                  {todayContext
                    ? `${todayContext.active_project_count} active project(s) and ${todayContext.task_counts.READY ?? 0} ready task(s) are available.`
                    : "Refresh the workspace to load your current planning context."}
                </p>
                <div className="today-summary">
                  <div>
                    <h3>Waiting and blocked</h3>
                    <ul aria-label="Waiting and blocked tasks">
                      {tasks
                        .filter(
                          (task) =>
                            task.status === "WAITING" ||
                            task.status === "BLOCKED",
                        )
                        .map((task) => (
                          <li key={task.id}>
                            {task.title}{" "}
                            <span className="status-pill">{task.status}</span>
                            {(task.people ?? []).length > 0 && (
                              <span className="person-kind">
                                {(task.people ?? [])
                                  .map((person) => person.display_name)
                                  .join(", ")}
                              </span>
                            )}
                          </li>
                        ))}
                    </ul>
                  </div>
                  <div>
                    <h3>Project health</h3>
                    <ul aria-label="Project health">
                      {projects.map((project) => {
                        const projectTasks = tasks.filter(
                          (task) => task.project_id === project.id,
                        );
                        const isActionable = projectTasks.some(
                          (task) =>
                            task.status === "READY" || task.status === "ACTIVE",
                        );
                        const health =
                          project.status === "WAITING"
                            ? "is waiting."
                            : isActionable
                              ? "has a next action."
                              : "needs a next action.";
                        return (
                          <li key={project.id}>
                            {project.title} <span>{health}</span>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                </div>
              </section>
              <section
                className="capture-panel"
                aria-labelledby="capture-heading"
              >
                <div>
                  <p className="eyebrow">Capture</p>
                  <h2 id="capture-heading">Quick capture</h2>
                  <p>Get it out of your head. Triage it when you are ready.</p>
                </div>
                <form onSubmit={submitInbox}>
                  <label className="sr-only" htmlFor="inbox-text">
                    Thought or reminder
                  </label>
                  <textarea
                    id="inbox-text"
                    value={inboxText}
                    onChange={(event) => setInboxText(event.target.value)}
                    placeholder="A thought, follow-up, or reminder…"
                    required
                  />
                  <button type="submit">Capture to inbox</button>
                </form>
              </section>
              <section className="task-panel" aria-labelledby="tasks-heading">
                <div className="section-heading">
                  <div>
                    <p className="eyebrow">Do</p>
                    <h2 id="tasks-heading">Your work queue</h2>
                  </div>
                  <span>
                    {tasks.filter((task) => task.status !== "DONE").length} open
                  </span>
                </div>
                <ul className="action-list" aria-label="Tasks">
                  {tasks
                    .filter((task) => task.status !== "DONE")
                    .map((task) => (
                      <li key={task.id}>
                        <div>
                          <strong>{task.title}</strong>
                          <span className="status-pill">{task.status}</span>
                          {(task.people ?? []).length > 0 && (
                            <span className="person-kind">
                              {(task.people ?? [])
                                .map((person) => person.display_name)
                                .join(", ")}
                            </span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => completeTask(task.id)}
                        >
                          Complete
                        </button>
                      </li>
                    ))}
                </ul>
              </section>
              <section className="inbox-panel" aria-labelledby="inbox-heading">
                <div className="section-heading">
                  <div>
                    <p className="eyebrow">Review</p>
                    <h2 id="inbox-heading">Inbox</h2>
                  </div>
                  <span>
                    {
                      inboxItems.filter((item) => item.status !== "PROCESSED")
                        .length
                    }{" "}
                    to review
                  </span>
                </div>
                <ul className="action-list">
                  {inboxItems.map((item) => (
                    <li key={item.id}>
                      <div>
                        <strong>{item.captured_text}</strong>
                        <span className="status-pill">{item.status}</span>
                      </div>
                      {item.status !== "PROCESSED" && (
                        <div className="inbox-actions">
                          <button
                            type="button"
                            className="primary-action"
                            onClick={() => convertInboxItem(item.id)}
                          >
                            Turn into task
                          </button>
                          <button
                            type="button"
                            onClick={() => processInboxItem(item.id)}
                          >
                            Mark reviewed
                          </button>
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            </div>
            <aside
              id="planning"
              className="planning-sidebar"
              aria-labelledby="planning-heading"
            >
              <p className="eyebrow">Decide</p>
              <h2 id="planning-heading">Planning recommendations</h2>
              <p>
                Set the time and energy you have, then ask for your best next
                actions.
              </p>
              <form onSubmit={requestPriorityRecommendations}>
                <label htmlFor="available-minutes">Available minutes</label>
                <input
                  id="available-minutes"
                  type="number"
                  min="1"
                  max="1440"
                  value={availableMinutes}
                  onChange={(event) => setAvailableMinutes(event.target.value)}
                  required
                />
                <label htmlFor="energy-level">Energy level</label>
                <select
                  id="energy-level"
                  value={energyLevel}
                  onChange={(event) => setEnergyLevel(event.target.value)}
                >
                  <option value="LOW">Low</option>
                  <option value="MEDIUM">Medium</option>
                  <option value="HIGH">High</option>
                  <option value="DEEP_WORK">Deep work</option>
                </select>
                <button className="primary-action" type="submit">
                  Recommend next actions
                </button>
              </form>
              {priorityRecommendations.length > 0 && (
                <ol
                  className="priority-recommendations"
                  aria-label="Priority recommendations"
                >
                  {priorityRecommendations.map((recommendation) => (
                    <li key={recommendation.task_id}>
                      <div>
                        <strong>
                          {recommendation.title ?? recommendation.task_id}
                        </strong>
                        <span>score {recommendation.score}</span>
                      </div>
                      <p>{recommendation.explanation}</p>
                      <ul
                        aria-label={`Factors for ${recommendation.title ?? recommendation.task_id}`}
                      >
                        {Object.entries(recommendation.factors).map(
                          ([factor, value]) => (
                            <li key={factor}>
                              {factor}: {value}
                            </li>
                          ),
                        )}
                      </ul>
                    </li>
                  ))}
                </ol>
              )}
            </aside>
          </div>
        )}
        {activeView === "tasks" && (
          <section
            id="tasks-view"
            role="tabpanel"
            aria-labelledby="tasks-tab"
            className="knowledge-workspace"
          >
            <div className="view-intro">
              <p className="eyebrow">Task detail</p>
              <h2>Tasks</h2>
              <p>
                Open a task to give it notes, a due date, an estimate, tags,
                and the importance and urgency the ranking engine reads.
              </p>
            </div>
            <div className="split-layout">
              <aside className="split-index">
                <button
                  type="button"
                  className="primary-action new-note"
                  onClick={startNewTask}
                >
                  New task
                </button>
                <ul className="note-list" aria-label="Task index">
                  {tasks.map((task) => (
                    <li key={task.id}>
                      <button
                        type="button"
                        className="note-link"
                        aria-current={selectedTask?.id === task.id}
                        onClick={() => selectTask(task.id)}
                      >
                        <strong>{task.title}</strong>
                        <span className="note-meta">
                          <span>{task.status}</span>
                          {(task.people ?? []).length > 0 && (
                            <span>
                              {(task.people ?? [])
                                .map((person) => person.display_name)
                                .join(", ")}
                            </span>
                          )}
                          {(task.tags ?? []).length > 0 && (
                            <span>{(task.tags ?? []).join(", ")}</span>
                          )}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
                <p className="note-count">{tasks.length} task(s)</p>
              </aside>
              <section className="split-pane">
                {selectedTask || creatingTask ? (
                  <>
                    <label htmlFor="task-title">Task title</label>
                    <input
                      id="task-title"
                      value={taskDetailTitle}
                      onChange={(event) => setTaskDetailTitle(event.target.value)}
                      placeholder="What needs doing?"
                    />
                    {creatingTask && (
                      <>
                        <label htmlFor="task-project">Project</label>
                        <select
                          id="task-project"
                          value={taskDetailProjectId}
                          onChange={(event) =>
                            setTaskDetailProjectId(event.target.value)
                          }
                        >
                          <option value="">No project</option>
                          {projects.map((project) => (
                            <option key={project.id} value={project.id}>
                              {project.title}
                            </option>
                          ))}
                        </select>
                      </>
                    )}
                    <label htmlFor="task-notes">Task notes</label>
                    <textarea
                      id="task-notes"
                      aria-label="Task notes"
                      value={taskNotes}
                      onChange={(event) => setTaskNotes(event.target.value)}
                    />
                    <div className="task-attributes">
                      <div>
                        <label htmlFor="task-due">Due date</label>
                        <input
                          id="task-due"
                          type="date"
                          value={taskDueDate}
                          onChange={(event) => setTaskDueDate(event.target.value)}
                        />
                      </div>
                      <div>
                        <label htmlFor="task-estimate">Estimated minutes</label>
                        <input
                          id="task-estimate"
                          type="number"
                          min={0}
                          value={taskEstimate}
                          onChange={(event) => setTaskEstimate(event.target.value)}
                        />
                      </div>
                      <div>
                        <label htmlFor="task-importance">Importance</label>
                        <select
                          id="task-importance"
                          value={String(presetValueFor(taskImportance))}
                          onChange={(event) =>
                            setTaskImportance(Number(event.target.value))
                          }
                        >
                          {PRIORITY_PRESETS.map((preset) => (
                            <option key={preset.label} value={String(preset.value)}>
                              {preset.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label htmlFor="task-urgency">Urgency</label>
                        <select
                          id="task-urgency"
                          value={String(presetValueFor(taskUrgency))}
                          onChange={(event) =>
                            setTaskUrgency(Number(event.target.value))
                          }
                        >
                          {PRIORITY_PRESETS.map((preset) => (
                            <option key={preset.label} value={String(preset.value)}>
                              {preset.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <label htmlFor="task-tags">Tags</label>
                    <input
                      id="task-tags"
                      value={taskTags}
                      placeholder="deep work, errand"
                      onChange={(event) => setTaskTags(event.target.value)}
                    />
                    <label htmlFor="task-waiting-for">Waiting for person</label>
                    <select
                      id="task-waiting-for"
                      value={taskWaitingForPerson}
                      onChange={(event) =>
                        setTaskWaitingForPerson(event.target.value)
                      }
                    >
                      <option value="">Nobody</option>
                      {people.map((person) => (
                        <option key={person.id} value={person.id}>
                          {person.display_name}
                        </option>
                      ))}
                    </select>
                    <fieldset className="people-picker">
                      <legend>People on this task</legend>
                      {people.length === 0 && (
                        <p className="empty-note">
                          Add people under Relationships first.
                        </p>
                      )}
                      {people.map((person) => (
                        <label key={person.id} className="people-choice">
                          <input
                            type="checkbox"
                            checked={taskPeopleIds.includes(person.id)}
                            onChange={() => toggleTaskPerson(person.id)}
                          />
                          <span>{person.display_name}</span>
                          {person.relationship_kind === "BUSINESS" && (
                            <span className="person-kind">{person.organization}</span>
                          )}
                        </label>
                      ))}
                    </fieldset>
                    <div className="note-actions">
                      <button
                        type="button"
                        className="primary-action"
                        disabled={savingTask}
                        onClick={saveTask}
                      >
                        {savingTask ? "Saving…" : "Save task"}
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="empty-note">
                    Select a task from the index, or start a new one.
                  </p>
                )}
              </section>
            </div>
          </section>
        )}
        {activeView === "relationships" && (
          <section
            id="relationships-view"
            role="tabpanel"
            aria-labelledby="relationships-tab"
            className="knowledge-workspace"
          >
            <div className="view-intro">
              <p className="eyebrow">People</p>
              <h2>Relationships</h2>
              <p>
                Track who matters to your work: personal contacts or business
                relationships with a company, contact details, and the tasks
                and projects they connect to.
              </p>
            </div>
            <div className="split-layout">
              <aside className="split-index">
                <button
                  type="button"
                  className="primary-action new-note"
                  onClick={startNewPerson}
                >
                  New person
                </button>
                <form onSubmit={searchPeople} aria-label="Search people">
                  <label htmlFor="person-query">Search people</label>
                  <input
                    id="person-query"
                    value={personQuery}
                    placeholder="name, company, or notes"
                    onChange={(event) => setPersonQuery(event.target.value)}
                  />
                </form>
                <ul className="note-list" aria-label="People index">
                  {people.map((person) => (
                    <li key={person.id}>
                      <button
                        type="button"
                        className="note-link"
                        aria-current={selectedPersonId === person.id}
                        onClick={() => selectPerson(person.id)}
                      >
                        <strong>{person.display_name}</strong>
                        <span className="note-meta">
                          <span>
                            {person.relationship_kind === "BUSINESS"
                              ? person.organization
                              : "Personal"}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
                <p className="note-count">{people.length} person(s)</p>
              </aside>
              <section className="split-pane">
                {personOpen || creatingPerson ? (
                  <>
                    <label htmlFor="person-name">Name</label>
                    <input
                      id="person-name"
                      value={draftPersonName}
                      onChange={(event) => setDraftPersonName(event.target.value)}
                      placeholder="Who are they?"
                    />
                    <label htmlFor="person-kind">Relationship type</label>
                    <select
                      id="person-kind"
                      value={draftPersonKind}
                      onChange={(event) => setDraftPersonKind(event.target.value)}
                    >
                      <option value="PERSONAL">Personal</option>
                      <option value="BUSINESS">Business</option>
                    </select>
                    {draftPersonKind === "BUSINESS" && (
                      <>
                        <label htmlFor="person-organization">Company</label>
                        <input
                          id="person-organization"
                          value={draftPersonOrganization}
                          onChange={(event) =>
                            setDraftPersonOrganization(event.target.value)
                          }
                          placeholder="Where do they work?"
                        />
                      </>
                    )}
                    <label htmlFor="person-email">Email</label>
                    <input
                      id="person-email"
                      type="email"
                      value={draftPersonEmail}
                      onChange={(event) => setDraftPersonEmail(event.target.value)}
                    />
                    <label htmlFor="person-phone">Phone</label>
                    <input
                      id="person-phone"
                      type="tel"
                      value={draftPersonPhone}
                      onChange={(event) => setDraftPersonPhone(event.target.value)}
                    />
                    <label htmlFor="person-notes">Notes</label>
                    <textarea
                      id="person-notes"
                      aria-label="Person notes"
                      value={draftPersonNotes}
                      onChange={(event) => setDraftPersonNotes(event.target.value)}
                    />
                    <div className="note-actions">
                      <button
                        type="button"
                        className="primary-action"
                        disabled={savingPerson}
                        onClick={savePerson}
                      >
                        {savingPerson ? "Saving…" : "Save person"}
                      </button>
                    </div>
                    {personContext && (
                      <div className="person-links">
                        <h3>Tasks ({personContext.tasks?.length ?? 0})</h3>
                        <ul aria-label="Tasks linked to this person">
                          {(personContext.tasks ?? []).map((task) => (
                            <li key={task.id}>
                              <button
                                type="button"
                                className="note-link"
                                onClick={() => {
                                  setActiveView("tasks");
                                  void selectTask(task.id);
                                }}
                              >
                                <strong>{task.title}</strong>
                                <span className="note-meta">
                                  <span>{task.status}</span>
                                </span>
                              </button>
                            </li>
                          ))}
                          {(personContext.tasks ?? []).length === 0 && (
                            <li className="empty-note">No open tasks.</li>
                          )}
                        </ul>
                        <h3>
                          Waiting for them ({personContext.waiting_for_task_count ?? 0})
                        </h3>
                        <ul aria-label="Tasks waiting on this person">
                          {(personContext.waiting_for_tasks ?? []).map((task) => (
                            <li key={task.id}>
                              <button
                                type="button"
                                className="note-link"
                                onClick={() => {
                                  setActiveView("tasks");
                                  void selectTask(task.id);
                                }}
                              >
                                <strong>{task.title}</strong>
                                <span className="note-meta">
                                  <span>{task.status}</span>
                                </span>
                              </button>
                            </li>
                          ))}
                          {(personContext.waiting_for_tasks ?? []).length === 0 && (
                            <li className="empty-note">Nothing is waiting on them.</li>
                          )}
                        </ul>
                        <h3>Projects ({personContext.projects?.length ?? 0})</h3>
                        <ul aria-label="Projects linked to this person">
                          {(personContext.projects ?? []).map((project) => (
                            <li key={project.id}>
                              {project.title}{" "}
                              <span className="status-pill">{project.status}</span>
                            </li>
                          ))}
                          {(personContext.projects ?? []).length === 0 && (
                            <li className="empty-note">No linked projects.</li>
                          )}
                        </ul>
                      </div>
                    )}
                  </>
                ) : (
                  <p className="empty-note">
                    Select a person from the index, or add a new one.
                  </p>
                )}
              </section>
            </div>
          </section>
        )}
        {activeView === "knowledge" && (
          <section
            id="knowledge-view"
            role="tabpanel"
            aria-labelledby="knowledge-tab"
            className="knowledge-workspace"
          >
            <div className="view-intro">
              <p className="eyebrow">Knowledge base</p>
              <h2>Notes</h2>
              <p>
                Browse the note index, open a note to read or edit it, and
                search with citations. Semantic indexing stays an explicit
                per-note action.
              </p>
            </div>
            <div className="split-layout">
              <aside className="split-index">
                <form onSubmit={searchKnowledge} aria-label="Search notes">
                  <label htmlFor="knowledge-query">
                    What are you looking for?
                  </label>
                  <input
                    id="knowledge-query"
                    value={knowledgeQuery}
                    onChange={(event) => setKnowledgeQuery(event.target.value)}
                    required
                  />
                  <label htmlFor="knowledge-search-mode">
                    Knowledge retrieval mode
                  </label>
                  <select
                    id="knowledge-search-mode"
                    value={knowledgeSearchMode}
                    onChange={(event) =>
                      setKnowledgeSearchMode(
                        event.target.value as KnowledgeSearchMode,
                      )
                    }
                  >
                    <option value="lexical">Lexical</option>
                    <option value="semantic">Semantic</option>
                    <option value="hybrid">Hybrid</option>
                  </select>
                  <div className="note-index-actions">
                    <button type="submit">Search knowledge</button>
                    {searchedQuery && (
                      <button
                        type="button"
                        className="link-button"
                        onClick={clearKnowledgeSearch}
                      >
                        Clear search
                      </button>
                    )}
                  </div>
                </form>
                <button
                  type="button"
                  className="primary-action new-note"
                  onClick={startNewNote}
                >
                  New note
                </button>
                <ul className="note-list" aria-label="Note index">
                  {searchedQuery
                    ? knowledgeResults.map((result) => (
                        <li key={result.document_id}>
                          <button
                            type="button"
                            className="note-link"
                            aria-current={selectedNoteId === result.document_id}
                            onClick={() => selectNote(result.document_id)}
                          >
                            <strong>
                              {result.title ?? "Untitled note"}
                            </strong>
                            <span className="note-snippet">
                              <SnippetText
                                snippet={result.matches[0].snippet}
                                highlights={result.matches[0].highlights}
                              />
                            </span>
                            <span className="note-meta">
                              <span>{matchStrength(result)}</span>
                              {result.matches.length > 1 && (
                                <span className="note-match-count">
                                  {result.matches.length} matches
                                </span>
                              )}
                            </span>
                          </button>
                        </li>
                      ))
                    : notes.map((note) => (
                        <li key={note.id}>
                          <button
                            type="button"
                            className="note-link"
                            aria-current={selectedNoteId === note.id}
                            onClick={() => selectNote(note.id)}
                          >
                            <strong>{note.title ?? "Untitled note"}</strong>
                            {(note.tags ?? []).length > 0 && (
                              <span className="note-meta">
                                {(note.tags ?? []).join(", ")}
                              </span>
                            )}
                          </button>
                        </li>
                      ))}
                </ul>
                {searchedQuery && knowledgeResults.length === 0 && (
                  <p className="empty-results">
                    No notes matched “{searchedQuery}”.
                  </p>
                )}
                <p className="note-count">
                  {searchedQuery
                    ? `${knowledgeResults.length} matching note(s)`
                    : `${notes.length} note(s)`}
                </p>
              </aside>
              <section className="split-pane">
                {noteOpen ? (
                  <>
                    <label htmlFor="note-title">Note title</label>
                    <input
                      id="note-title"
                      ref={noteTitleRef}
                      value={draftTitle}
                      onChange={(event) => setDraftTitle(event.target.value)}
                      placeholder="Untitled note"
                    />
                    <label htmlFor="note-markdown">Note</label>
                    <textarea
                      id="note-markdown"
                      aria-label="Note"
                      value={draftMarkdown}
                      onChange={(event) => setDraftMarkdown(event.target.value)}
                    />
                    <label htmlFor="note-tags">Tags</label>
                    <input
                      id="note-tags"
                      value={draftTags}
                      placeholder="reference, work"
                      onChange={(event) => setDraftTags(event.target.value)}
                    />
                    <div className="note-actions">
                      <button
                        type="button"
                        className="primary-action"
                        disabled={savingNote}
                        onClick={saveNote}
                      >
                        {savingNote ? "Saving…" : "Save note"}
                      </button>
                      {selectedNoteId && (
                        <button
                          type="button"
                          className="quiet-button"
                          onClick={indexNote}
                        >
                          Index semantically
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <p className="empty-note">
                    Select a note from the index, or start a new one.
                  </p>
                )}
              </section>
            </div>
          </section>
        )}
        {activeView === "admin" && (
          <section
            id="admin-view"
            role="tabpanel"
            aria-labelledby="admin-tab"
            className="admin-workspace"
          >
            <div className="view-intro">
              <p className="eyebrow">Lower-frequency operations</p>
              <h2>Administration</h2>
              <p>
                Manage the structure behind your daily workflow and run
                controlled imports. These tools are intentionally separate from
                Today.
              </p>
            </div>
            <div className="admin-grid">
              <section className="admin-import">
                <h3>Import Mem export</h3>
                <p>
                  Use a relative path beneath the configured server import root.
                  Browser uploads and file browsing are deliberately disabled.
                </p>
                <form onSubmit={submitMemImport}>
                  <label htmlFor="mem-export-path">Mem export path</label>
                  <input
                    id="mem-export-path"
                    value={memExportPath}
                    onChange={(event) => setMemExportPath(event.target.value)}
                    placeholder="exports/mem"
                    required
                  />
                  <button className="primary-action" type="submit">
                    Import Mem export
                  </button>
                </form>
                {latestImport && (
                  <div className="import-result">
                    <p>
                      {latestImport.status}: {latestImport.items_seen} seen;{" "}
                      {latestImport.items_created} created,{" "}
                      {latestImport.items_updated} updated,{" "}
                      {latestImport.items_skipped} skipped,{" "}
                      {latestImport.items_failed} failed.
                    </p>
                    {latestImport.items_failed > 0 && (
                      <button type="button" onClick={retryMemImport}>
                        Retry failed import
                      </button>
                    )}
                  </div>
                )}
              </section>
              <section>
                <h3>Create area</h3>
                <form onSubmit={submitArea}>
                  <label htmlFor="area-name">Name</label>
                  <input
                    id="area-name"
                    value={areaName}
                    onChange={(event) => setAreaName(event.target.value)}
                    required
                  />
                  <button type="submit">Create area</button>
                </form>
                <ul>
                  {areas.map((area) => (
                    <li key={area.id}>{area.name}</li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>Create project</h3>
                <form onSubmit={submitProject}>
                  <label htmlFor="project-title">Title</label>
                  <input
                    id="project-title"
                    value={projectTitle}
                    onChange={(event) => setProjectTitle(event.target.value)}
                    required
                  />
                  <button type="submit">Create project</button>
                </form>
                <ul>
                  {projects.map((project) => (
                    <li key={project.id}>
                      {project.title}{" "}
                      <span className="status-pill">{project.status}</span>
                    </li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>Create task</h3>
                <form onSubmit={submitTask}>
                  <label htmlFor="task-title">Title</label>
                  <input
                    id="task-title"
                    value={taskTitle}
                    onChange={(event) => setTaskTitle(event.target.value)}
                    required
                  />
                  <label htmlFor="task-project">Project for task</label>
                  <select
                    id="task-project"
                    value={taskProjectId}
                    onChange={(event) => setTaskProjectId(event.target.value)}
                  >
                    <option value="">No project</option>
                    {projects.map((project) => (
                      <option key={project.id} value={project.id}>
                        {project.title}
                      </option>
                    ))}
                  </select>
                  <button type="submit">Create task</button>
                </form>
              </section>
              <section>
                <h3>Add dependency</h3>
                <form onSubmit={submitDependency}>
                  <label htmlFor="dependency-task">Task</label>
                  <select
                    id="dependency-task"
                    value={dependencyTaskId}
                    onChange={(event) =>
                      setDependencyTaskId(event.target.value)
                    }
                    required
                  >
                    <option value="">Select task</option>
                    {tasks.map((task) => (
                      <option key={task.id} value={task.id}>
                        {task.title}
                      </option>
                    ))}
                  </select>
                  <label htmlFor="dependency-target">Depends on</label>
                  <select
                    id="dependency-target"
                    value={dependencyTargetId}
                    onChange={(event) =>
                      setDependencyTargetId(event.target.value)
                    }
                    required
                  >
                    <option value="">Select prerequisite</option>
                    {tasks
                      .filter((task) => task.id !== dependencyTaskId)
                      .map((task) => (
                        <option key={task.id} value={task.id}>
                          {task.title}
                        </option>
                      ))}
                  </select>
                  <button type="submit">Add dependency</button>
                </form>
              </section>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
