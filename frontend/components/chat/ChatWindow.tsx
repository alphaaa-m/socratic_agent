"use client";

import { useEffect, useRef } from "react";

import { MessageBubble } from "@/components/chat/MessageBubble";
import { orderMessages } from "@/lib/message-order";
import type { Assessment, Message } from "@/types/api";

export function ChatWindow({ messages, assessments = [], isResponding }: { messages: Message[]; assessments?: Assessment[]; isResponding: boolean }) {
  const newest = useRef<HTMLDivElement>(null);
  const orderedMessages = orderMessages(messages);

  useEffect(() => {
    const target = newest.current;
    if (target && typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages, isResponding]);

  if (!orderedMessages.length && !isResponding) {
    return <section className="chat-log empty-chat" role="log" aria-live="polite" aria-label="Tutoring conversation"><div><span className="chat-star" aria-hidden>✳</span><h2>Start by asking a question.</h2><p>Share what you know so far, even if you’re unsure.</p></div></section>;
  }

  return (
    <section className="chat-log" role="log" aria-live="polite" aria-label="Tutoring conversation">
      {orderedMessages.map((message) => <MessageBubble key={message.id} message={message} assessment={assessments.find((item) => item.message_id === message.id)} />)}
      {isResponding && (
        <div className="message-row agent" aria-label="Tutor is typing">
          <div className="typing-bubble"><span /><span /><span /></div>
        </div>
      )}
      <div ref={newest} />
    </section>
  );
}
