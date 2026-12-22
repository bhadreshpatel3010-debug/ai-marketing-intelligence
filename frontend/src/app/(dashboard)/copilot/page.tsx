"use client";

import React, { useState } from "react";
import { Bot, Send, Sparkles, User } from "lucide-react";
import { CopilotCanvas } from "@/components/copilot/CopilotCanvas";
import { api, CopilotMetadata } from "@/lib/api";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  metadata?: CopilotMetadata | null;
}

const STARTER_PROMPTS = [
  "Compare campaign ROAS across channels and check factory capacity",
  "Which Enterprise Hot leads have the highest estimated pipeline value?",
  "Summarize key product positioning from our uploaded brand documents",
];

export default function CopilotPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content:
        "Hello! I am your AI Marketing & Industrial Copilot. Ask me to analyze campaign SQL metrics, search your marketing documents, or check real-time plant SKU capacity.",
    },
  ]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [activeMetadata, setActiveMetadata] = useState<CopilotMetadata | null>(
    null
  );

  const sendQuestion = async (questionText: string) => {
    const trimmed = questionText.trim();
    if (!trimmed || streaming) return;

    setInput("");
    setStreaming(true);

    setMessages((prev) => [
      ...prev,
      { role: "user", content: trimmed },
      { role: "assistant", content: "" },
    ]);

    let latestMeta: CopilotMetadata | null = null;

    try {
      await api.streamCopilot(trimmed, {
        onMetadata: (meta) => {
          latestMeta = meta;
          setActiveMetadata(meta);
        },
        onToken: (tokenText) => {
          setMessages((prev) => {
            const updated = [...prev];
            const last = updated[updated.length - 1];
            if (last && last.role === "assistant") {
              updated[updated.length - 1] = {
                ...last,
                content: last.content + tokenText,
                metadata: latestMeta,
              };
            }
            return updated;
          });
        },
        onDone: () => {
          setStreaming(false);
        },
        onError: (errMsg) => {
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = {
              role: "assistant",
              content: `Error: ${errMsg}. Make sure you clicked '1-Click Demo Login' in the sidebar.`,
            };
            return updated;
          });
          setStreaming(false);
        },
      });
    } catch (err) {
      setStreaming(false);
      alert(err instanceof Error ? err.message : "Failed to connect to Copilot");
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendQuestion(input);
  };

  return (
    <div className="mx-auto flex h-[calc(100vh-4rem)] max-w-7xl flex-col gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">
          AI Marketing & Industrial Copilot
        </h1>
        <p className="text-xs text-slate-400">
          Powered by LangGraph Supervisor + Google Gemini Free Tier + Live MQTT Telemetry
        </p>
      </div>

      {/* Split Screen Workspace */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Pane: Streaming Conversation */}
        <div className="flex min-h-0 flex-col rounded-2xl border border-slate-800 bg-[#0d1322] lg:col-span-6">
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.map((msg, idx) => (
              <div
                key={idx}
                onClick={() => msg.metadata && setActiveMetadata(msg.metadata)}
                className={`flex gap-3 ${
                  msg.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                {msg.role === "assistant" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600/20 text-indigo-400">
                    <Bot className="h-4 w-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    msg.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "cursor-pointer border border-slate-800 bg-slate-900/90 text-slate-200 hover:border-slate-700"
                  }`}
                >
                  <p className="whitespace-pre-wrap">
                    {msg.content || (streaming && idx === messages.length - 1 ? "Thinking..." : "")}
                  </p>
                  {msg.metadata && (
                    <span className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-indigo-400">
                      <Sparkles className="h-3 w-3" />
                      Click to inspect visual output
                    </span>
                  )}
                </div>

                {msg.role === "user" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-slate-300">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* Starter Prompt Pills */}
          <div className="flex flex-wrap gap-1.5 border-t border-slate-800/80 px-4 py-2.5">
            {STARTER_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={streaming}
                onClick={() => sendQuestion(prompt)}
                className="rounded-full border border-slate-700/80 bg-slate-900/80 px-3 py-1 text-[11px] text-slate-300 transition hover:border-indigo-500/50 hover:text-white disabled:opacity-50"
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Input Bar */}
          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 border-t border-slate-800 p-3.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about ROAS, leads, brand docs, or factory capacity..."
              className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>

        {/* Right Pane: Dynamic Generative BI Canvas */}
        <div className="min-h-0 lg:col-span-6">
          <CopilotCanvas metadata={activeMetadata} />
        </div>
      </div>
    </div>
  );
}
