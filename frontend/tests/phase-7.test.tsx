import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { server } from "./mocks/server";

import { DocumentUploadForm } from "@/components/admin/DocumentUploadForm";
import { DocumentTable } from "@/components/admin/DocumentTable";
import { RetrievalTester } from "@/components/admin/RetrievalTester";
import type { Page } from "@/types/api";
import type { DocumentResponse } from "@/services/documents";

/* ------------------------------------------------------------------ */
/*  Mocks                                                             */
/* ------------------------------------------------------------------ */
const mocks = vi.hoisted(() => ({
  currentUser: vi.fn(),
  subjects: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), refresh: vi.fn(), push: vi.fn() }),
  usePathname: () => "/admin/documents",
}));

vi.mock("@/hooks/useUsers", () => ({
  useCurrentUser: () => mocks.currentUser(),
}));

vi.mock("@/hooks/useSubjects", () => ({
  useSubjects: () => mocks.subjects(),
}));

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */
function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function wrap(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

const fakeUser = {
  id: "u1",
  name: "Admin",
  email: "admin@test.com",
  role: "admin" as const,
  is_active: true,
  created_at: "2026-01-01",
};

const fakeSubjects = [
  { id: "s1", name: "Biology", description: null, is_active: true, owner_id: null, is_default: true, created_at: "2026-01-01" },
];

const fakeDocPage: Page<DocumentResponse> = {
  items: [
    {
      id: "d1",
      subject_id: "s1",
      title: "Bio Notes",
      description: null,
      file_name: "bio.pdf",
      source: null,
      status: "indexed",
      error_message: null,
      created_at: "2026-06-01T00:00:00Z",
    },
    {
      id: "d2",
      subject_id: "s1",
      title: "Failed Doc",
      description: null,
      file_name: "bad.txt",
      source: null,
      status: "failed",
      error_message: "PDF produced no text.",
      created_at: "2026-06-02T00:00:00Z",
    },
  ],
  total: 2,
  limit: 20,
  offset: 0,
};

/* ------------------------------------------------------------------ */
/*  Tests                                                              */
/* ------------------------------------------------------------------ */
describe("Phase 7 admin documents UI", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    vi.restoreAllMocks();
    mocks.currentUser.mockReturnValue({ data: fakeUser, isLoading: false, error: null });
    mocks.subjects.mockReturnValue({ data: fakeSubjects, isLoading: false, error: null });
  });

  it("upload form validates that a file is required", async () => {
    render(<DocumentUploadForm />, { wrapper: wrap(makeClient()) });
    expect(screen.getByText("Subject")).toBeInTheDocument();
    expect(screen.getByText("Title")).toBeInTheDocument();
    fireEvent.submit(screen.getByRole("button", { name: "Upload" }).closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("Please select a file.");
  });

  it("upload form rejects unsupported extensions and mismatched MIME types", async () => {
    render(<DocumentUploadForm />, { wrapper: wrap(makeClient()) });
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "s1" } });
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Test document" } });
    const form = screen.getByRole("button", { name: "Upload" }).closest("form")!;
    const fileInput = screen.getByLabelText(/File/);

    fireEvent.change(fileInput, {
      target: { files: [new File(["data"], "bad.exe", { type: "application/octet-stream" })] },
    });
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("Allowed file types");

    fireEvent.change(fileInput, {
      target: { files: [new File(["data"], "bad.txt", { type: "application/pdf" })] },
    });
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("MIME type does not match");
  });

  it("upload form rejects files larger than 10 MB", async () => {
    render(<DocumentUploadForm />, { wrapper: wrap(makeClient()) });
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "s1" } });
    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Large document" } });
    fireEvent.change(screen.getByLabelText(/File/), {
      target: { files: [new File([new Uint8Array(10 * 1024 * 1024 + 1)], "large.txt", { type: "text/plain" })] },
    });
    fireEvent.submit(screen.getByRole("button", { name: "Upload" }).closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("10 MB or smaller");
  });

  it("document table shows status badge and error message", async () => {
    server.use(
      http.get("*/api/proxy/documents", () => HttpResponse.json(fakeDocPage)),
    );
    render(<DocumentTable />, { wrapper: wrap(makeClient()) });
    expect(await screen.findByText("Bio Notes")).toBeInTheDocument();
    expect(screen.getByText("indexed")).toBeInTheDocument();
    expect(screen.getByText("failed")).toBeInTheDocument();
    expect(screen.getByText("PDF produced no text.")).toBeInTheDocument();
  });

  it("document table shows delete confirmation flow", async () => {
    server.use(
      http.get("*/api/proxy/documents", () => HttpResponse.json(fakeDocPage)),
    );
    render(<DocumentTable />, { wrapper: wrap(makeClient()) });
    await screen.findByText("Bio Notes");

    const deleteButtons = screen.getAllByText("Delete");
    fireEvent.click(deleteButtons[0]);
    expect(screen.getByText("Confirm Delete")).toBeInTheDocument();
  });

  it("document status polling stops after the list is indexed", async () => {
    let requests = 0;
    server.use(
      http.get("*/api/proxy/documents", () => {
        requests += 1;
        return HttpResponse.json(fakeDocPage);
      }),
    );
    render(<DocumentTable />, { wrapper: wrap(makeClient()) });
    expect(await screen.findByText("Bio Notes")).toBeInTheDocument();

    await new Promise((resolve) => setTimeout(resolve, 3200));
    expect(requests).toBe(1);
  });

  it("retrieval tester submits a query and displays returned chunks", async () => {
    server.use(
      http.post("*/api/proxy/documents/search", async ({ request }) => {
        expect(await request.json()).toEqual({
          subject_id: "s1",
          query: "photosynthesis",
          top_k: 4,
        });
        return HttpResponse.json([
          {
            chunk_id: "c1",
            document_id: "d1",
            title: "Bio Notes",
            score: 0.92,
            content: "Plants use light energy during photosynthesis.",
          },
        ]);
      }),
    );
    render(<RetrievalTester />, { wrapper: wrap(makeClient()) });

    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "s1" } });
    fireEvent.change(screen.getByLabelText("Query"), {
      target: { value: "photosynthesis" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByText("Plants use light energy during photosynthesis.")).toBeInTheDocument();
    expect(screen.getByText("Score: 0.920")).toBeInTheDocument();
  });
});
