import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { createSession } from "@/services/sessions";
import { listTopics } from "@/services/topics";
import { server } from "./mocks/server";

describe("topic-based session API services", () => {
  it("loads topics for the selected subject from the backend", async () => {
    server.use(
      http.get("*/api/proxy/subjects/subject-1/topics", () =>
        HttpResponse.json([
          {
            id: "topic-1",
            subject_id: "subject-1",
            name: "Cell structure",
            description: "Cell parts and functions",
            created_at: "2026-12-08T00:00:00Z",
          },
        ]),
      ),
    );

    await expect(listTopics("subject-1")).resolves.toMatchObject([
      { id: "topic-1", name: "Cell structure" },
    ]);
  });

  it("includes the selected topic ID when creating a topic-based session", async () => {
    server.use(
      http.post("*/api/proxy/sessions", async ({ request }) => {
        expect(await request.json()).toEqual({ subject_id: "subject-1", topic_id: "topic-1" });
        return HttpResponse.json({
          id: "session-1",
          subject_id: "subject-1",
          topic_id: "topic-1",
          topic_name: "Cell structure",
          title: "New session",
          status: "active",
          started_at: "2026-12-08T00:00:00Z",
          ended_at: null,
        });
      }),
    );

    await expect(createSession({ subjectId: "subject-1", topicId: "topic-1" })).resolves.toMatchObject({
      topic_id: "topic-1",
      topic_name: "Cell structure",
    });
  });

  it("sends a null topic ID when starting general learning", async () => {
    server.use(
      http.post("*/api/proxy/sessions", async ({ request }) => {
        expect(await request.json()).toEqual({ subject_id: "subject-1", topic_id: null });
        return HttpResponse.json({
          id: "session-general",
          subject_id: "subject-1",
          topic_id: null,
          topic_name: null,
          title: "New session",
          status: "active",
          started_at: "2026-12-08T00:00:00Z",
          ended_at: null,
        });
      }),
    );

    await expect(createSession({ subjectId: "subject-1" })).resolves.toMatchObject({
      topic_id: null,
      topic_name: null,
    });
  });
});
