"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import React, { useMemo, useState } from "react";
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
} from "@/components/ui";
import { ROUTES } from "@/lib/navigation/routes";
import {
  useCreateDoctorConversation,
  useDoctorCases,
  useDoctorConversationDetail,
  useDoctorConversations,
  useSendDoctorAiMessage,
} from "@/lib/queries/useDoctorPortal";
import {
  aiAssistantMessageSchema,
  type AiAssistantMessageValues,
} from "@/lib/schemas/aiAssistance";
import type { AiChatMessage } from "@/types";

const DOCTOR_QUICK_PROMPTS = [
  "Can you summarize the available preliminary findings?",
  "Help organize clinical notes for this case.",
  "Explain the terminology in the AI observation.",
  "What should I double-check before signing the report?",
];

const INITIAL_DOCTOR_MESSAGES: AiChatMessage[] = [
  {
    id: "doctor-welcome",
    sender: "assistant",
    timestamp: "Ready",
    isPlaceholderNotice: true,
    content:
      "Hello Doctor. I can help organize AI preliminary observations, summarize available report details, and assist with structuring your clinical notes. Your independent clinical assessment always remains the basis for the final report.",
  },
];

export default function DoctorAiAssistantPage() {
  const { data: cases = [] } = useDoctorCases();
  const { data: conversations = [] } = useDoctorConversations();
  const createConversationMutation = useCreateDoctorConversation();
  const chatMutation = useSendDoctorAiMessage();

  const [activeConversationId, setActiveConversationId] = useState("");
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [optimisticMessages, setOptimisticMessages] = useState<AiChatMessage[]>(
    [],
  );

  const {
    data: conversationDetail,
    isLoading: isLoadingConversation,
  } = useDoctorConversationDetail(activeConversationId);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AiAssistantMessageValues>({
    resolver: zodResolver(aiAssistantMessageSchema),
    defaultValues: {
      message: "",
      scanId: "",
    },
  });

  const caseOptions = useMemo(
    () =>
      cases.map((c) => ({
        value: c.id,
        label: `Case #${c.id} · ${c.patientName} (${c.scanTitle})`,
      })),
    [cases],
  );

  const conversationOptions = useMemo(
    () =>
      conversations.map((conv) => ({
        value: conv.id,
        label: `${conv.title} (${conv.messageCount} msgs)`,
      })),
    [conversations],
  );

  const renderedMessages: AiChatMessage[] = useMemo(() => {
    const persisted: AiChatMessage[] = (
      conversationDetail?.messages ?? []
    ).map((m) => ({
      id: m.id,
      sender: m.role === "user" ? "patient" : "assistant",
      content: m.content ?? "",
      timestamp: m.createdAt,
    }));
    if (persisted.length === 0 && optimisticMessages.length === 0) {
      return INITIAL_DOCTOR_MESSAGES;
    }
    return [...persisted, ...optimisticMessages];
  }, [conversationDetail, optimisticMessages]);

  const isBusy =
    createConversationMutation.isPending || chatMutation.isPending;

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || isBusy) return;

    setLocalError(null);
    reset({ message: "", scanId: selectedCaseId });

    let conversationId = activeConversationId;
    if (!conversationId) {
      try {
        const created = await createConversationMutation.mutateAsync({
          title: trimmed.slice(0, 60),
        });
        conversationId = created.id;
        setActiveConversationId(created.id);
      } catch (err) {
        setLocalError(
          err instanceof Error
            ? err.message
            : "Unable to create a new conversation. Please try again.",
        );
        return;
      }
    }

    const tempId = "doctor-pending";
    setOptimisticMessages((prev) => [
      ...prev,
      {
        id: `${tempId}-${prev.length + 1}`,
        sender: "patient",
        content: trimmed,
        timestamp: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
      },
    ]);

    chatMutation.mutate(
      {
        conversationId,
        message: trimmed,
        caseId: selectedCaseId || undefined,
      },
      {
        onSuccess: () => {
          setOptimisticMessages([]);
        },
        onError: (err) => {
          setOptimisticMessages([]);
          setLocalError(err.message);
        },
      },
    );
  };

  const onSubmit = (values: AiAssistantMessageValues) => {
    void sendMessage(values.message);
  };

  const handleNewConversation = () => {
    if (isBusy) return;
    setActiveConversationId("");
    setOptimisticMessages([]);
    setLocalError(null);
    chatMutation.reset();
    createConversationMutation.reset();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <BackButton
          label="Back to Dashboard"
          fallbackHref={ROUTES.doctor.dashboard}
        />
        <div className="flex items-center gap-2">
          <Badge variant="info">Clinical AI Companion</Badge>
          <Link href={ROUTES.doctor.pendingCases}>
            <Button variant="outline" size="sm">
              <Icon name="clipboard-list" size={15} />
              <span>Pending Cases</span>
            </Button>
          </Link>
        </div>
      </div>

      <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-heading text-2xl font-bold text-charcoal inline-flex items-center gap-2.5">
            <Icon name="message-circle" size={24} className="text-medical-blue" />
            <span>Doctor AI Assistant</span>
          </h1>
          <p className="font-sans text-sm text-charcoal/80">
            Organize clinical notes, summarize preliminary AI findings, and
            support second-look case reviews.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full lg:w-auto lg:min-w-[28rem]">
          <Select
            label="Conversation History"
            placeholder={
              conversationOptions.length > 0
                ? "New conversation"
                : "Start a new chat"
            }
            disabled={isBusy}
            options={conversationOptions}
            value={activeConversationId}
            onChange={(e) => {
              setActiveConversationId(e.target.value);
              setOptimisticMessages([]);
              setLocalError(null);
            }}
          />

          <Select
            label="Case Context (Optional)"
            placeholder={
              caseOptions.length > 0
                ? "Attach a patient case"
                : "No backend cases loaded"
            }
            disabled={caseOptions.length === 0 || isBusy}
            options={caseOptions}
            value={selectedCaseId}
            onChange={(e) => setSelectedCaseId(e.target.value)}
          />
        </div>
      </div>

      <Card className="overflow-hidden">
        <div className="bg-medical-blue text-clinical-white px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-heading text-base font-semibold">
              Clinical Decision Support Chat
            </p>
            <p className="font-medical text-[11px] text-ice-blue">
              {activeConversationId
                ? `Conversation: ${activeConversationId.slice(0, 8)}`
                : "New conversation"}
              {selectedCaseId ? ` · Case Context: #${selectedCaseId.slice(0, 8)}` : ""}
            </p>
          </div>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={isBusy}
            onClick={handleNewConversation}
          >
            <Icon name="refresh" size={14} />
            <span>New Chat</span>
          </Button>
        </div>

        <CardContent className="p-0">
          <div
            aria-live="polite"
            className="p-5 space-y-4 max-h-[28rem] overflow-y-auto bg-clinical-white"
          >
            {isLoadingConversation && activeConversationId ? (
              <div className="py-8 flex items-center justify-center gap-2 text-medical-blue">
                <Spinner size="sm" label="Loading conversation history" />
                <span className="font-sans text-xs text-charcoal">
                  Loading conversation history...
                </span>
              </div>
            ) : (
              renderedMessages.map((msg) => {
                const isDoctor = msg.sender === "patient";
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${
                      isDoctor ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`max-w-2xl rounded-lg px-4 py-3 text-sm font-sans leading-relaxed ${
                        isDoctor
                          ? "bg-medical-blue text-clinical-white"
                          : "bg-ice-blue text-charcoal border border-navy-grey w-full sm:w-auto"
                      }`}
                    >
                      {!isDoctor && (
                        <p className="font-medical text-[11px] font-medium uppercase text-medical-blue mb-2">
                          MediCue Clinical Assistant
                        </p>
                      )}
                      {isDoctor ? (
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
              })
            )}

            {isBusy && (
              <div className="flex items-start">
                <div className="rounded-lg px-4 py-3 bg-ice-blue border border-navy-grey text-xs font-medical text-charcoal/80">
                  Clinical Assistant is organizing a response...
                </div>
              </div>
            )}
          </div>

          <div className="px-5 py-3 border-t border-navy-grey bg-ice-blue/40">
            <Alert variant="alert">
              AI Preliminary Support Only: The assistant never diagnoses
              patients or approves/signs medical reports.
            </Alert>
          </div>

          <div className="px-5 py-3 border-t border-navy-grey bg-clinical-white flex flex-wrap gap-2">
            {DOCTOR_QUICK_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={isBusy}
                onClick={() => void sendMessage(prompt)}
                className="px-3 py-1.5 rounded-md border border-navy-grey bg-ice-blue/60 text-xs font-sans text-charcoal hover:bg-ice-blue hover:border-medical-blue active:bg-navy-grey/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-medical-blue disabled:opacity-50 cursor-pointer transition-colors duration-150"
              >
                {prompt}
              </button>
            ))}
          </div>

          <form
            onSubmit={handleSubmit(onSubmit)}
            noValidate
            className="p-4 border-t border-navy-grey bg-ice-blue/30 flex flex-col sm:flex-row items-stretch sm:items-start gap-3"
          >
            <div className="flex-1">
              <Input
                aria-label="Ask Doctor AI Assistant"
                placeholder="Ask about preliminary findings or note organization..."
                disabled={isBusy}
                error={errors.message?.message}
                {...register("message")}
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              size="md"
              isLoading={isBusy}
              loadingText="Sending..."
              className="sm:w-28"
            >
              <Icon name="send" size={15} />
              <span>Send</span>
            </Button>
          </form>

          {(localError || chatMutation.isError) && (
            <div className="px-4 pb-4">
              <Alert variant="alert" title="Unable to Send Message">
                {localError || chatMutation.error?.message}
              </Alert>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
