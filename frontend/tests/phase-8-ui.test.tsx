import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RegisterForm } from "@/components/auth/RegisterForm";
import { HintButton } from "@/components/chat/HintButton";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { SessionStatusBar } from "@/components/chat/SessionStatusBar";
import { SummaryDialog } from "@/components/chat/SummaryDialog";
import { messagesQueryKey, useHint } from "@/hooks/useMessages";
import type { Assessment, HintResponse, Message, Page, SessionSummary } from "@/types/api";
import { server } from "./mocks/server";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn(), refresh: vi.fn() }),
}));

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function wrap(client: QueryClient) {
  return function QueryWrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

describe("Phase 8 missing component and hook tests", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    push.mockReset();
  });

  describe("MessageBubble variants", () => {
    const baseMessage: Message = {
      id: "msg-1",
      session_id: "sess-1",
      sender: "agent",
      message_type: "guidance",
      content: "What happens if you multiply both sides?",
      created_at: "2026-10-21T00:00:00Z",
    };

    it("renders guidance, hint, and student bubbles with feedback chip only on student messages", () => {
      const assessment: Assessment = {
        id: "assess-1",
        session_id: "sess-1",
        message_id: "msg-2",
        correctness_score: 0.4,
        reasoning_score: 0.3,
        confidence_score: 0.8,
        difficulty_level: 2,
        misconception: "hidden-misconception",
        feedback: "Check the denominator carefully.",
        resolves_goal: false,
        created_at: "2026-10-21T00:00:01Z",
      };

      const { rerender } = render(<MessageBubble message={baseMessage} />);
      expect(screen.getByRole("article", { name: "Tutor message" })).toBeInTheDocument();
      expect(screen.getByText("Tutor")).toBeInTheDocument();

      rerender(<MessageBubble message={{ ...baseMessage, id: "msg-h", message_type: "hint", content: "Start with 6." }} />);
      expect(screen.getByRole("article", { name: "Hint message" })).toBeInTheDocument();
      expect(screen.getByText("💡 Hint")).toBeInTheDocument();

      rerender(
        <MessageBubble
          message={{ ...baseMessage, id: "msg-2", sender: "student", message_type: "response", content: "2/5" }}
          assessment={assessment}
        />,
      );
      expect(screen.getByRole("article", { name: "You message" })).toBeInTheDocument();
      expect(screen.getByText("Check the denominator carefully.")).toBeInTheDocument();
      expect(screen.queryByText("hidden-misconception")).not.toBeInTheDocument();
    });
  });

  describe("HintButton states", () => {
    it("handles idle, requesting, and disabled states", () => {
      const onRequest = vi.fn();
      const { rerender } = render(<HintButton onRequest={onRequest} isRequesting={false} />);

      const button = screen.getByRole("button", { name: "💡 Get a hint" });
      expect(button).toBeEnabled();
      fireEvent.click(button);
      expect(onRequest).toHaveBeenCalledTimes(1);

      rerender(<HintButton onRequest={onRequest} isRequesting />);
      const requestingButton = screen.getByRole("button", { name: "Getting hint…" });
      expect(requestingButton).toBeDisabled();

      rerender(<HintButton onRequest={onRequest} isRequesting={false} disabled />);
      expect(screen.getByRole("button", { name: "💡 Get a hint" })).toBeDisabled();
    });
  });

  describe("SummaryDialog states", () => {
    const emptyFallbackSummary: SessionSummary = {
      outcome: "unresolved",
      overview: "Fallback overview.",
      key_concepts: [],
      strengths: [],
      misconceptions_addressed: [],
      areas_to_review: [],
      next_steps: [],
      generated_by: "fallback",
    };

    it("renders nothing when closed, shows fallback note when open, and triggers onClose", () => {
      const onClose = vi.fn();
      const { rerender } = render(<SummaryDialog summary={emptyFallbackSummary} open={false} onClose={onClose} />);
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

      rerender(<SummaryDialog summary={emptyFallbackSummary} open onClose={onClose} />);
      const dialog = screen.getByRole("dialog", { name: "Session summary" });
      expect(within(dialog).getByText("This summary uses the information saved during your session.")).toBeInTheDocument();
      expect(within(dialog).getAllByText("Nothing to add for this section.")).toHaveLength(5);

      fireEvent.click(within(dialog).getByRole("button", { name: "Done" }));
      expect(onClose).toHaveBeenCalledTimes(1);
    });
  });

  describe("SessionStatusBar", () => {
    it("displays learner level, difficulty indicator, and hint level", () => {
      render(
        <SessionStatusBar
          state={{
            status: "active",
            difficulty: 3,
            hint_level: 1,
            resolved: false,
            learner_level: "intermediate",
            rag_status: "off",
          }}
        />,
      );
      expect(screen.getByText("Level: intermediate")).toBeInTheDocument();
      expect(screen.getByLabelText("Difficulty 3 out of 5")).toHaveTextContent("●●●○○");
      expect(screen.getByText("Hint level: 1/3")).toBeInTheDocument();
    });
  });

  describe("RegisterForm", () => {
    it("shows validation errors for invalid inputs", async () => {
      render(<RegisterForm />);
      fireEvent.click(screen.getByRole("button", { name: "Create account" }));

      expect(await screen.findByText("Enter your name.")).toBeInTheDocument();
      expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
      expect(screen.getByText("Password must be at least 8 characters.")).toBeInTheDocument();
    });

    it("shows server errors and navigates to login after successful registration", async () => {
      server.use(
        http.post("http://localhost:3000/api/proxy/auth/register", () =>
          HttpResponse.json({ error: { code: "CONFLICT", message: "Email already exists." } }, { status: 409 }),
        ),
      );
      render(<RegisterForm />);
      fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Amina" } });
      fireEvent.change(screen.getByLabelText("Email"), { target: { value: "amina@example.com" } });
      fireEvent.change(screen.getByLabelText(/Password/), { target: { value: "Secret123" } });
      fireEvent.click(screen.getByRole("button", { name: "Create account" }));

      expect(await screen.findByRole("alert")).toHaveTextContent("Email already exists.");
      expect(push).not.toHaveBeenCalled();

      server.use(
        http.post("http://localhost:3000/api/proxy/auth/register", () =>
          HttpResponse.json({ id: "u1", name: "Amina", email: "amina@example.com", role: "student" }, { status: 201 }),
        ),
      );
      fireEvent.click(screen.getByRole("button", { name: "Create account" }));
      await waitFor(() => expect(push).toHaveBeenCalledWith("/login"));
    });
  });

  describe("useHint hook", () => {
    it("appends the hint message on success and invalidates on TURN_CONFLICT", async () => {
      const sessionId = "sess-hint";
      const client = makeClient();
      const initial: Message = {
        id: "m0",
        session_id: sessionId,
        sender: "agent",
        message_type: "guidance",
        content: "Where would you begin?",
        created_at: "2026-10-21T00:00:00Z",
      };
      client.setQueryData<Page<Message>>(messagesQueryKey(sessionId), {
        items: [initial],
        total: 1,
        limit: 50,
        offset: 0,
      });

      const hintReply: HintResponse = {
        agent_message: {
          id: "m1",
          session_id: sessionId,
          sender: "agent",
          message_type: "hint",
          content: "Try multiplying 2 and 3.",
          created_at: "2026-10-21T00:00:01Z",
        },
        session_state: {
          status: "active",
          difficulty: 2,
          hint_level: 1,
          resolved: false,
          learner_level: "beginner",
          rag_status: "off",
        },
      };

      server.use(
        http.post(`http://localhost:3000/api/proxy/sessions/${sessionId}/hints`, () => HttpResponse.json(hintReply, { status: 201 })),
        http.get(`http://localhost:3000/api/proxy/sessions/${sessionId}/messages`, () =>
          HttpResponse.json({ items: [initial, hintReply.agent_message], total: 2, limit: 50, offset: 0 }),
        ),
      );

      const onSuccess = vi.fn();
      const onError = vi.fn();
      const { result } = renderHook(() => useHint(sessionId, { onSuccess, onError }), { wrapper: wrap(client) });

      await act(async () => {
        result.current.mutate();
      });

      await waitFor(() => expect(onSuccess).toHaveBeenCalledWith(hintReply));
      expect(client.getQueryData<Page<Message>>(messagesQueryKey(sessionId))?.items.map((m) => m.id)).toEqual(["m0", "m1"]);

      const invalidateSpy = vi.spyOn(client, "invalidateQueries");
      server.use(
        http.post(`http://localhost:3000/api/proxy/sessions/${sessionId}/hints`, () =>
          HttpResponse.json({ error: { code: "TURN_CONFLICT", message: "Turn conflict" } }, { status: 409 }),
        ),
      );

      await act(async () => {
        result.current.mutate();
      });

      await waitFor(() => expect(onError).toHaveBeenCalled());
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["messages", sessionId] });
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["sessions", sessionId] });
    });
  });
});
