"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { BackButton } from "@/components/layout";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  ChatMarkdown,
  Icon,
  Input,
  Select,
  Spinner,
  type SelectOption,
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useCreatePatientConversation,
  usePatientConversations,
  usePatientConversationDetail,
  useSendAiAssistantMessage,
} from "@/lib/queries/usePatientAiAssistance";
import { usePatientScans } from "@/lib/queries/usePatientRecords";
import {
  aiAssistantMessageSchema,
  type AiAssistantMessageValues,
} from "@/lib/schemas/aiAssistance";
import type { AiChatMessage } from "@/types";

const QUICK_PROMPTS = [
  "I don't understand what my X-ray report says.",
  "What questions should I ask my doctor?",
  "How do I upload or compare my scans?",
  "How do I book an appointment with a specialist?",
];

const INITIAL_MESSAGES: AiChatMessage[] = [
  {
    id: "welcome-assistant",
    sender: "assistant",
    timestamp: "Ready",
    isPlaceholderNotice: true,
    content:
      "Hello! I'm your MediCue AI companion. I'm here to help explain medical terms in simple everyday language and guide you through your scans, reports, or appointments. How can I help you today?",
  },
];

let optimisticIdCounter = 0;

interface BrowserSpeechRecognition {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
}

function PatientAiAssistantContent() {
  const searchParams = useSearchParams();
  const initialScanId = searchParams.get("scanId") ?? "";

  const { data: scans = [] } = usePatientScans();
  const { data: conversations = [] } = usePatientConversations();
  const [selectedConversationId, setSelectedConversationId] = useState<
    string | null
  >(null);
  const createConversation = useCreatePatientConversation();
  const conversationDetailQuery = usePatientConversationDetail(
    selectedConversationId ?? "",
  );
  const chatMutation = useSendAiAssistantMessage();
  const [localMessages, setLocalMessages] = useState<AiChatMessage[]>([]);
  const [selectedScanId, setSelectedScanId] = useState(initialScanId);
  const [isListening, setIsListening] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<AiAssistantMessageValues>({
    resolver: zodResolver(aiAssistantMessageSchema),
    defaultValues: {
      message: "",
      scanId: "",
    },
  });

  const scanOptions = useMemo(
    () =>
      scans.map((scan) => ({
        value: scan.id,
        label: `${scan.title} (${scan.uploadedAt})`,
      })),
    [scans],
  );

  const conversationOptions = useMemo<SelectOption[]>(
    () => [
      { value: "new", label: "Create new conversation" },
      ...conversations.map((c) => ({ value: c.id, label: c.title })),
    ],
    [conversations],
  );

  const backendMessages = useMemo(() => {
    if (!selectedConversationId || !conversationDetailQuery.data) {
      return INITIAL_MESSAGES;
    }
    return conversationDetailQuery.data.messages.map((m) => ({
      id: m.id,
      sender: m.role === "user" ? "patient" : "assistant",
      content: m.content ?? "",
      timestamp: m.createdAt,
    }));
  }, [selectedConversationId, conversationDetailQuery.data]);

  const messages = useMemo(
    () => [...backendMessages, ...localMessages],
    [backendMessages, localMessages],
  );

  const sendMessage = useCallback(async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chatMutation.isPending) return;

    const timestamp = new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });

    const optimisticId = `patient-${++optimisticIdCounter}`;
    setLocalMessages((prev) => [
      ...prev,
      {
        id: optimisticId,
        sender: "patient",
        content: trimmed,
        timestamp,
      },
    ]);
    reset({ message: "", scanId: selectedScanId });

    // Ensure a conversation exists before sending; never send with an empty ID.
    let convId = selectedConversationId;
    if (!convId) {
      try {
        const result = await createConversation.mutateAsync({
          title: "New conversation",
        });
        convId = result.id;
        setSelectedConversationId(convId);
      } catch {
        setLocalMessages((prev) => prev.filter((m) => m.id !== optimisticId));
        return;
      }
    }

    chatMutation.mutate(
      { conversationId: convId, message: trimmed },
      {
        onSuccess: () => {
          // The mutation succeeded; the backend now owns all messages.
          // Clear local optimistic state so messages render exactly once
          // from backendMessages after the query invalidation refetch.
          setLocalMessages([]);
        },
      },
    );
  }, [
    chatMutation,
    createConversation,
    selectedConversationId,
    selectedScanId,
    reset,
  ]);

  const handleConversationChange = (
    e: React.ChangeEvent<HTMLSelectElement>,
  ) => {
    const value = e.target.value;
    if (value === "new") {
      setSelectedConversationId(null);
      setLocalMessages([]);
      return;
    }
    setSelectedConversationId(value);
    setLocalMessages([]);
  };

  const handleVoiceInput = () => {
    setVoiceError(null);
    if (typeof window === "undefined") return;

    const win = window as unknown as {
      SpeechRecognition?: new () => BrowserSpeechRecognition;
      webkitSpeechRecognition?: new () => BrowserSpeechRecognition;
    };
    const SpeechRecognitionCtor =
      win.SpeechRecognition ?? win.webkitSpeechRecognition;

    if (!SpeechRecognitionCtor) {
      setVoiceError(
        "Voice input is not supported in this browser. Please type your question below.",
      );
      return;
    }

    try {
      const recognition = new SpeechRecognitionCtor();
      recognition.lang = "en-US";
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      setIsListening(true);
      recognition.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript ?? "";
        if (transcript) {
          setValue("message", transcript, { shouldValidate: true });
        }
      };
      recognition.onerror = (event) => {
        setIsListening(false);
        if (event.error === "not-allowed") {
          setVoiceError(
            "Microphone permission was denied. Please allow microphone access or type your question.",
          );
        } else {
          setVoiceError(
            "Could not capture voice input. Please try again or type your question.",
          );
        }
      };
      recognition.onend = () => {
        setIsListening(false);
      };
      recognition.start();
    } catch {
      setIsListening(false);
      setVoiceError("Unable to start voice recognition in this browser.");
    }
  };

  const onSubmit = useCallback(
    (values: AiAssistantMessageValues) => {
      sendMessage(values.message);
    },
    [sendMessage],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.patient.dashboard}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">AI Assistance</Badge>
          <Link
            href={
              selectedScanId
                ? ROUTES.patient.xrayAnalysisForScan(selectedScanId)
                : ROUTES.patient.xrayAnalysis
            }
          >
            <Button variant="outline" size="sm">
              <Icon name="scan" size={15} />
              <span>View Full Scan</span>
            </Button>
          </Link>
        </div>
      </div>

      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-heading text-2xl font-bold text-charcoal inline-flex items-center gap-2.5">
            <Icon name="message-circle" size={24} className="text-medical-blue" />
            <span>AI Health Assistant</span>
          </h1>
          <p className="font-sans text-sm text-charcoal/80">
            Ask questions in everyday language to understand your medical
            reports, scans, or next steps.
          </p>
        </div>

        <div className="flex flex-wrap gap-4 w-full">
          <div className="w-full lg:w-72">
            <Select
              label="Conversation"
              placeholder="Select or create a conversation"
              disabled={chatMutation.isPending}
              options={conversationOptions}
              value={selectedConversationId ?? "new"}
              onChange={handleConversationChange}
            />
          </div>
          <div className="w-full lg:w-72">
            <Select
              label="Scan Context (Optional)"
              placeholder={
                scanOptions.length > 0
                  ? "Attach a scan context"
                  : "No backend scans loaded"
              }
              disabled={scanOptions.length === 0 || chatMutation.isPending}
              options={scanOptions}
              value={selectedScanId}
              onChange={(e) => setSelectedScanId(e.target.value)}
            />
          </div>
        </div>
      </div>

      <Card className="overflow-hidden">
        <div className="bg-medical-blue text-clinical-white px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-heading text-base font-semibold">
              AI Health Chat
            </p>
            <p className="font-medical text-[11px] text-ice-blue">
              {selectedScanId
                ? `Context: ${selectedScanId}`
                : "Friendly Patient Companion"}
            </p>
          </div>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={chatMutation.isPending}
            onClick={() => {
              setSelectedConversationId(null);
              setLocalMessages([]);
              setVoiceError(null);
              chatMutation.reset();
            }}
          >
            <Icon name="trash" size={14} />
            <span>Clear Chat</span>
          </Button>
        </div>

        <CardContent className="p-0">
          <div
            aria-live="polite"
            className="p-5 space-y-4 max-h-[28rem] overflow-y-auto bg-clinical-white"
          >
            {messages.map((msg) => {
              const isPatient = msg.sender === "patient";
              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${
                    isPatient ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className={`max-w-2xl rounded-lg px-4 py-3 text-sm font-sans leading-relaxed ${
                      isPatient
                        ? "bg-medical-blue text-clinical-white"
                        : "bg-ice-blue text-charcoal border border-navy-grey w-full sm:w-auto"
                    }`}
                  >
                    {!isPatient && (
                      <p className="font-medical text-[11px] font-medium uppercase text-medical-blue mb-2">
                        MediCue AI Companion
                      </p>
                    )}
                    {isPatient ? (
                      <p className="whitespace-pre-wrap break-words">
                        {msg.content}
                      </p>
                    ) : (
                      <ChatMarkdown content={msg.content} />
                    )}
                  </div>
                  <span className="font-medical text-[10px] text-charcoal/60 mt-1 px-1">
                    {msg.timestamp}
                  </span>
                </div>
              );
            })}

            {chatMutation.isPending && (
              <div className="flex items-start">
                <div className="rounded-lg px-4 py-3 bg-ice-blue border border-navy-grey text-xs font-medical text-charcoal/80">
                  MediCue AI is typing...
                </div>
              </div>
            )}
          </div>

          <div className="px-5 py-3 border-t border-navy-grey bg-ice-blue/40">
            <Alert variant="alert">
              AI preliminary guidance only. Your doctor is always the right
              person to confirm what findings mean for your health.
            </Alert>
          </div>

          <div className="px-5 py-3 border-t border-navy-grey bg-clinical-white flex flex-wrap gap-2">
            {QUICK_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={chatMutation.isPending}
                onClick={() => sendMessage(prompt)}
                className="px-3 py-1.5 rounded-md border border-navy-grey bg-ice-blue/60 text-xs font-sans text-charcoal hover:bg-ice-blue hover:border-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue disabled:opacity-50 cursor-pointer transition-colors duration-150"
              >
                {prompt}
              </button>
            ))}
          </div>

          {voiceError && (
            <div className="px-4 pt-3">
              <Alert variant="info">{voiceError}</Alert>
            </div>
          )}

          <form
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="p-4 border-t border-navy-grey bg-ice-blue/30 flex flex-col sm:flex-row items-stretch sm:items-start gap-2.5"
          >
            <div className="flex-1">
              <Input
                aria-label="Ask MediCue AI a question"
                placeholder="Ask MediCue AI about your scan or report..."
                disabled={chatMutation.isPending}
                error={errors.message?.message}
                {...register("message")}
              />
            </div>

            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant={isListening ? "danger" : "outline"}
                size="md"
                disabled={chatMutation.isPending}
                onClick={handleVoiceInput}
                aria-label="Voice input"
              >
                <Icon name="mic" size={16} />
                <span>{isListening ? "Listening..." : "Voice"}</span>
              </Button>

              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={chatMutation.isPending}
                loadingText="Sending..."
              >
                <Icon name="send" size={15} />
                <span>Send</span>
              </Button>
            </div>
          </form>

          {chatMutation.isError && (
            <div className="px-4 pb-4">
              <Alert variant="alert" title="Unable to Send Message">
                {chatMutation.error.message}
              </Alert>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function PatientAiAssistantPage() {
  return (
    <Suspense
      fallback={
        <Card>
          <CardContent className="py-12 flex items-center justify-center gap-2 text-medical-blue">
            <Spinner size="md" label="Loading AI assistant" />
            <span className="font-sans text-sm text-charcoal">
              Loading AI assistant...
            </span>
          </CardContent>
        </Card>
      }
    >
      <PatientAiAssistantContent />
    </Suspense>
  );
}
