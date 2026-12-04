"use client";
import { requestReviewSession, fetchReviewMutation } from '@/features/agent/lib/review-session';

import { projectCommunicationEditIdentities, documentQuantityRoleLabel, DOCUMENT_EQUIPMENT_MARKER, documentSourceFunctionAssignments, documentFactIdentity, documentEvidenceCounts, documentDeviceQuestions, documentRequestSource, documentReviewSource, restoredDocumentSourceEditIntent, restoredDocumentSourceEditIsCurrent, type RestoredDocumentSourceEditIntent, type RestoredDocumentSourceIdentity, reviewDocumentEquipment, type ReviewedDocumentEquipment, type DocumentTechnologyDecision } from '@/features/agent/lib/document-clarification';
import type { AgentInput } from "@/features/agent/lib/agent-response";
import { readConversation, type ConversationSnapshot } from '@/features/agent/lib/conversation-client';
import { wizardContextForRequest, wizardConversationMatches, wizardQuestionFromConversation, wizardReceipt, wizardRequestRevision, wizardTargets, type WizardCommand } from '@/features/agent/lib/wizard-protocol';
import { acceptWizardStart, retainWizardStartPacket, reuseWizardStartAttempt, wizardStartIntent, wizardStartLifecycleMatches, type WizardStartAttempt, type WizardStartLifecycle } from '@/features/agent/lib/wizard-start';
import { readAssistantContext } from "@/features/agent/lib/assistant-context";
import type { AssistantGraphState } from "@/shared/lib/index.ts";
import type { ChatAttachment } from "@/features/agent/lib/chat-attachments";
import { completeWizardDocumentText, MAX_CHAT_FILE_BYTES } from "@/features/agent/lib/chat-attachments";
import { readDocumentIntakeResponse, documentRequestErrorMessage, referenceDesignMarker, type ReferenceDesignRecord, type ReferenceSource, type DocumentIntakeProposal } from '@/features/agent/lib/engineering-agent';
import { emptyValueOriginDraft, restoreValueOriginDraft, legacyValueOriginReviewRequired, valueOriginReviewCanSubmit, valueOriginAcceptance, type ValueOriginDraft } from '@/features/agent/lib/reference-value-origin-review';
import { ReferenceValueOriginReview } from './reference-value-origin-review';
import { AgentChatComposer } from "./agent-chat-composer";
import { ProjectDraftEditor, type ProjectDraftStatus } from '../../projects/ui/project-draft-editor';

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import { FormEvent, KeyboardEvent, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { EngineeringAgentUIMessage, EngineeringProposal } from "@/features/agent/lib/engineering-agent";
import { loadWizardProposal } from '@/features/agent/lib/proposal-client';
import { registeredTechnologies, searchTechnologies } from "@/features/communication/lib/technology-catalog-selection";
import { getCatalog } from "@/shared/api/api";
import { selectSimulationSnapshot } from "@/features/simulation/lib/simulation-result";
import {
  activateEngineeringAgentWizardSession,
  clearPendingEngineeringAgentTask,
  engineeringAgentWorkflowProgress,
  ENGINEERING_AGENT_PENDING_TASK_KEY,
  ENGINEERING_AGENT_TASK_EVENT,
  finishEngineeringAgentWizardSession,
  persistEngineeringAgentTask,
  readPendingEngineeringAgentTask,
  updatePendingEngineeringAgentTask,
  type EngineeringAgentTask,
} from "@/features/agent/lib/agent-task-events";
import {
  readEngineeringAgentHistory,
  saveEngineeringAgentHistory,
} from "@/features/agent/lib/agent-chat-history";
import { uniqueMessagesById } from "@/features/agent/lib/agent-message-history";
import { agentBuildProgressPercent, agentRunHasDurableOutcome, agentRunIsActive, agentReviewStep, readAgentRunStatus, resolveAgentRunStep, wizardCanReturnToQuestionnaire, wizardRunCanRetry, wizardRunNeedsAutomaticRecovery } from "@/features/agent/lib/agent-run-status";
import { requestWizardCancellation } from "@/features/agent/lib/wizard-cancellation";
import { traceWizardDiagnostic, wizardReadinessDiagnostic, wizardSourceFingerprint, writeWizardDiagnostic } from '@/features/agent/lib/wizard-diagnostics';
import { parameterProgressTarget, parametersAreWorking, symbolicProgressAt, wizardAnalysisHeading } from "@/features/agent/lib/wizard-progress";
import { canonicalCommunicationSystem, engineeringDomainEvidence, extractEngineeringSpecification, extractNetworkArchitectureMode, isEngineeringControllerDevice, wizardDocumentAnalysisRequired, type EngineeringHardwareCounts } from "@/features/agent/lib/engineering-specification";
import { engineeringDraftContents } from '@/features/agent/lib/engineering-draft';
import { prepareEngineeringSpecification } from '@/features/agent/lib/functional-device-design';
import { SENSOR_MEASUREMENTS, sensorMeasurement, selectSensorMeasurement, selectSensorMeasurements } from '@/features/agent/lib/sensor-measurements';
import { actuatorCommands, actuatorCommandChoice, proposedActuatorCommand, resolvedActuatorCommands, selectActuatorCommand, unresolvedActuatorCommands } from '@/features/agent/lib/actuator-commands';
import { proposedDeviceConnection, selectDeviceConnectionInTask } from '@/features/agent/lib/device-connections';
import { parseProjectIntake, projectIntakeKey } from '@/features/agent/lib/project-intake';
import { WizardIntakeStore } from '@/features/agent/lib/wizard-intake-client';
import { invalidateRestoredReferenceFailure, referenceFailureForHydratedInput, referenceInputSignature, referenceSignatureMatches, restoreReferenceDesignMode } from '@/features/agent/lib/reference-signature';
import {
  buildEquipmentClusters,
  equipmentClusterBusWarnings,
  equipmentClusterBusIssues,
  hmiSignalKey,
  hmiSelectionsFromRoutes,
  hmiSelectionsForRequest,
  selectHmiSignals,
  reviewedEquipmentCluster,
  equipmentClusterGraphPrompt,
  equipmentClusterSummary,
  equipmentTermMeaning,
  type EquipmentClusterAssignment,
} from "@/features/agent/lib/equipment-clustering";
import { inspectAgentText } from "@/features/agent/lib/agent-output-safety";
import { publishEngineeringModelChanged } from "@/features/engineering/lib/engineering-events";
import {
  listAllEngineeringObjects,
  recordEquipmentAssignmentLearning,
  retrieveEquipmentAssignmentLearning,
  retrieveGenerationExperience,
  type FunctionalPartnerSuggestion,
  type EquipmentAssignmentLearningSuggestion,
} from "@/shared/api/engineering-api";
import { approveRoutes, listRoutes } from "@/features/routing/lib/routing-api";
import { routingApprovalProgress } from "@/features/routing/lib/routing-approval";
import type { EngineeringObject, EngineeringResource, RoutingEntry, Technology, TechnologyDomain } from "@/shared/api/types";
import { DEFAULT_BUS_PARTICIPANT_LIMITS, busBranchCapacity } from "@/features/communication/lib/bus-settings";
import { compactProjectId, readActiveProjectId, withProjectParam, SETTINGS_EVENT } from "@/features/settings/lib/user-settings";
import {
  defaultWizardTechnologyIds,
  normalizeEngineeringWizardSettings,
  wizardQuestionnaireSteps,
  WIZARD_PROCESS_GROUP as PROCESS_GROUP,
  WIZARD_SCOPE_GROUP as SCOPE_GROUP,
} from "@/features/engineering/lib/engineering-wizard-settings";
import { topologyClusterKnowledgeSummary } from "@/features/network/lib/topology-cluster-knowledge";
import {
  approvePreflightWarnings,
  createOptimizationProposal,
  getPreflightSnapshot,
  getWorkflow,
  getWorkflowSummary,
  getWorkflowSnapshots,
  setWorkflowContext,
  type IntelligenceRecommendation,
  type WorkflowState,
  type WorkflowStatus,
  type WorkflowStepId,
} from "@/features/workflow/lib/workflow-api";
import { WORKFLOW_CHANGED_EVENT } from "../../workflow/ui/workflow-header";
import { AgentToolResult } from "./agent-tool-result";
import { WorkloadProgress } from "./workload-progress";
import { EngineeringAgentEventCard, EngineeringValueDetails } from "./engineering-agent-event";
import { WizardPreflightReview } from './wizard-preflight-review';

const EQUIPMENT_CATEGORIES = [
  { key: "gateways", label: "Gateways", type: "Gateway" },
  { key: "ecus", label: "Controller", type: "Controller" },
  { key: "sensors", label: "Sensoren", type: "SensorController" },
  { key: "actuators", label: "Aktoren", type: "ActuatorController" },
] as const;

function suggestedClusterBusName(label: string, index: number, needsNumber: boolean) {
  const cluster = label
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/gi, "_")
    .replace(/^_+|_+$/g, "")
    .replace(/_+/g, "_") || "System";
  return needsNumber ? `${cluster}_${String(index).padStart(2, "0")}` : cluster;
}

function agentHistoryRevision(messages: EngineeringAgentUIMessage[]) {
  const lastMessage = messages.at(-1);
  if (!lastMessage) return "empty";
  const parts = lastMessage.parts.map((part) => {
    if (part.type === "text") return `text:${part.text.length}:${part.text.slice(-48)}`;
    const toolPart = part as { state?: string; toolCallId?: string; output?: unknown };
    const outputLength = toolPart.output === undefined ? 0 : JSON.stringify(toolPart.output).length;
    return `${part.type}:${toolPart.state ?? ""}:${toolPart.toolCallId ?? ""}:${outputLength}`;
  }).join("|");
  return `${messages.length}:${lastMessage.id}:${lastMessage.role}:${parts}`;
}

export function AgentChatCore({
  compact = false,
  projectId,
  routingApprovalComplete = false,
  draftRequest,
  onStateChange,
}: {
  compact?: boolean;
  projectId?: string;
  routingApprovalComplete?: boolean;
  draftRequest?: { id: number; text: string } | null;
  onStateChange?: (state: AssistantGraphState) => void;
}) {
  const activeProjectId = projectId?.trim() || readActiveProjectId();
  const transport = useMemo(
    () => new DefaultChatTransport({
      api: "/api/agent/chat",
      headers: () => ({ "X-Project-ID": activeProjectId }),
      body: () => ({ context: { ...readAssistantContext(), active_project_id: readActiveProjectId() } }),
    }),
    [activeProjectId],
  );
  const { messages, sendMessage, setMessages, status, error, regenerate, clearError } = useChat<EngineeringAgentUIMessage>({
    id: `engineering-agent-${activeProjectId}`,
    transport,
  });
  const [input, setInput] = useState("");
  const requestedMode = useRef<string | null>(null);
  useEffect(() => { requestedMode.current = null; }, [activeProjectId]);
  function chooseMode(label: string) {
    requestedMode.current = ({ 'Architektur erstellen': 'CREATE_ARCHITECTURE', 'Signal prüfen': 'VALIDATE_SIGNAL',
      'Trace analysieren': 'ANALYZE_TRACE', 'Finding bewerten': 'ASSESS_FINDING' } as Record<string, string>)[label];
    inputRef.current?.focus();
  }
  const [historyReady, setHistoryReady] = useState(false);
  const [pendingTask, setPendingTask] = useState<EngineeringAgentTask | null>(null);
  const [taskNotice, setTaskNotice] = useState('');
  const consumedDraftRef = useRef<number | null>(null);
  const threadRef = useRef<HTMLDivElement>(null);
  const followBottomRef = useRef(true);
  const [newAnswer, setNewAnswer] = useState(false);
  const [visibleCount, setVisibleCount] = useState(20);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const publishedToolResultsRef = useRef(new Set<string>());
  const taskRunStartingRef = useRef(false);
  const activeAutomaticTaskRef = useRef<EngineeringAgentTask | null>(null);
  const previousStatusRef = useRef(status);
  const persistedHistoryRevisionRef = useRef("");

  function submit(text: string, attachments: ChatAttachment[]) {
    if (readActiveProjectId() !== activeProjectId) { setTaskNotice('Das Projekt wurde gewechselt. Bitte den Assistenten im aktuellen Projekt öffnen.'); return; }
    if (!historyReady || !text.trim() || (status !== "ready" && status !== "error")) return;
    clearError();
    followBottomRef.current = true;
    if (!attachments.length && isInlineConfirmation(text) && status === 'ready') {
      if (confirmationRequest) {
        allowRequestedAction(text);
      } else {
        void sendMessage({ text: buildInlineConfirmationPrompt(text, stableMessages) });
      }
      setInput("");
      return;
    }
    void sendMessage({ parts: [{ type: 'text', text }, ...attachments.map(data => ({ type: 'data-attachment' as const, data }))] },
      { body: { context: { ...readAssistantContext(), active_project_id: activeProjectId, requested_mode: requestedMode.current } } });
    requestedMode.current = null;
    setInput("");
  }

  const busy = status === "submitted" || status === "streaming";
  useEffect(() => { onStateChange?.(error ? 'error' : status === 'submitted' ? 'thinking' : status === 'streaming' ? 'responding' : 'idle'); }, [error, onStateChange, status]);
  const busyLabel = status === "submitted"
    ? "bereitet den Engineering-Auftrag vor …"
    : "führt Simulator-Schritte aus …";
  const stableMessages = useMemo(() => uniqueMessagesById(messages), [messages]);
  const activityEntries = useMemo(() => buildAgentActivity(stableMessages, busy, error?.message), [stableMessages, busy, error]);
  const detectedConfirmationRequest = useMemo(() => findPendingConfirmation(stableMessages), [stableMessages]);
  const latestAssistantMessageId = useMemo(
    () => [...stableMessages].reverse().find((message) => message.role === "assistant")?.id ?? "",
    [stableMessages],
  );
  const confirmationRequest = detectedConfirmationRequest?.routingReview && routingApprovalComplete
    ? null
    : detectedConfirmationRequest;

  const runTask = useCallback(async (task: EngineeringAgentTask) => {
    if (
      !historyReady
      || !task.text.trim()
      || status !== "ready"
      || taskRunStartingRef.current
      || activeAutomaticTaskRef.current !== null
      || (task.projectId && task.projectId !== activeProjectId)
    ) return;
    if (task.gate === "routing-approval" && !routingApprovalComplete) return;

    taskRunStartingRef.current = true;
    setTaskNotice('');
    let runnableTask = task;
    try {
      if (task.workflowTarget) {
        const workflow = await getWorkflowSummary();
        if (workflow.context.agent_wizard_status) { setTaskNotice('Dieser Auftrag gehört zum Engineering-Wizard. Bitte dort fortsetzen.'); return; }
        const progress = engineeringAgentWorkflowProgress(task, workflow.statuses, workflow.versions);
        if (progress.complete) {
          clearPendingEngineeringAgentTask(activeProjectId);
          setPendingTask(null);
          setTaskNotice('Der vorbereitete Auftrag ist bereits abgeschlossen.');
          return;
        }
        if (progress.blockedStep) {
          setTaskNotice(`Zuerst den Fehler im Workflow-Schritt ${progress.blockedStep} prüfen.`);
          updatePendingEngineeringAgentTask({
            ...task,
            gate: undefined,
            paused: true,
            lastWorkflowSignature: progress.signature,
          });
          return;
        }
        runnableTask = updatePendingEngineeringAgentTask({
          ...task,
          gate: undefined,
          paused: false,
          lastWorkflowSignature: progress.signature,
          lastDispatchAt: Date.now(),
          noProgressRuns: task.paused ? 0 : task.noProgressRuns,
        }) ?? task;
        activeAutomaticTaskRef.current = runnableTask;
      } else {
        window.sessionStorage.removeItem(ENGINEERING_AGENT_PENDING_TASK_KEY);
      }

      setPendingTask(null);
      await sendMessage(
        { text: runnableTask.text },
        runnableTask.workflowTarget
          ? { body: { workflowTarget: runnableTask.workflowTarget } }
          : undefined,
      );
    } catch (error) {
      if (activeAutomaticTaskRef.current === runnableTask) activeAutomaticTaskRef.current = null;
      setPendingTask(task);
      setTaskNotice(error instanceof Error ? error.message : 'Der Auftrag konnte nicht gestartet werden.');
    } finally {
      taskRunStartingRef.current = false;
    }
  }, [activeProjectId, historyReady, routingApprovalComplete, sendMessage, status]);

  useEffect(() => {
    let active = true;
    setHistoryReady(false);
    setPendingTask(readPendingEngineeringAgentTask(activeProjectId));
    setTaskNotice('');
    activeAutomaticTaskRef.current = null;
    void readEngineeringAgentHistory<EngineeringAgentUIMessage>(activeProjectId).then((storedMessages) => {
      if (!active) return;
      persistedHistoryRevisionRef.current = agentHistoryRevision(storedMessages);
      publishedToolResultsRef.current = historicalToolResultKeys(storedMessages);
      setMessages(storedMessages);
      setHistoryReady(true);
    });
    return () => {
      active = false;
    };
  }, [activeProjectId, setMessages]);

  useEffect(() => {
    if (!historyReady || status !== "ready") return;
    if (stableMessages.length !== messages.length) {
      setMessages(stableMessages);
      return;
    }
    const revision = agentHistoryRevision(stableMessages);
    if (revision === persistedHistoryRevisionRef.current) return;
    const timeout = window.setTimeout(() => {
      void saveEngineeringAgentHistory(activeProjectId, stableMessages).then((saved) => {
        if (saved) persistedHistoryRevisionRef.current = revision;
      });
    }, 800);
    return () => window.clearTimeout(timeout);
  }, [activeProjectId, historyReady, messages.length, setMessages, stableMessages, status]);

  useEffect(() => {
    if (!historyReady || (status !== 'ready' && status !== 'error')) return;
    let active = true;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      void readEngineeringAgentHistory<EngineeringAgentUIMessage>(activeProjectId).then(remote => {
        if (!active) return;
        setMessages(current => {
          const merged = new Map(remote.map(message => [message.id, message]));
          current.forEach(message => { const saved = merged.get(message.id); if (!saved || message.parts.length > saved.parts.length) merged.set(message.id, message); });
          const next = [...merged.values()].slice(-60);
          return agentHistoryRevision(next) === agentHistoryRevision(current) ? current : next;
        });
      });
    }, 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [activeProjectId, historyReady, setMessages, status]);

  useEffect(() => {
    const thread = threadRef.current;
    if (thread && followBottomRef.current) thread.scrollTop = thread.scrollHeight;
    else if (thread) setNewAnswer(true);
  }, [stableMessages, busy]);

  useEffect(() => {
    stableMessages.forEach((message) => {
      message.parts.forEach((part, index) => {
        if (!part.type.startsWith("tool-")) return;
        const toolPart = part as { state: string; output?: unknown; toolCallId?: string };
        if (toolPart.state !== "output-available") return;
        const resultKey = toolPart.toolCallId ?? `${message.id}:${index}`;
        if (publishedToolResultsRef.current.has(resultKey)) return;
        publishedToolResultsRef.current.add(resultKey);
        for (const item of canonicalObjectsFromToolOutput(toolPart.output)) {
          publishEngineeringModelChanged(item);
        }
      });
    });
  }, [stableMessages]);

  useEffect(() => {
    // The widget captures this before lazy-mounting the chat. Opening a question
    // prepares an editable draft; it never submits or replaces an existing one.
    if (!draftRequest || consumedDraftRef.current === draftRequest.id) return;
    consumedDraftRef.current = draftRequest.id;
    setInput(current => current.trim() ? `${current}\n\n${draftRequest.text}` : draftRequest.text);
    inputRef.current?.focus();
  }, [draftRequest]);

  useEffect(() => {
    const handleTask = (event: Event) => {
      const task = (event as CustomEvent<EngineeringAgentTask>).detail;
      if (task?.text?.trim() && (!task.projectId || task.projectId === activeProjectId)) {
        setPendingTask(task);
        setTaskNotice('');
      }
    };
    window.addEventListener(ENGINEERING_AGENT_TASK_EVENT, handleTask);
    return () => window.removeEventListener(ENGINEERING_AGENT_TASK_EVENT, handleTask);
  }, [activeProjectId]);

  useEffect(() => {
    const previousStatus = previousStatusRef.current;
    previousStatusRef.current = status;
    const automaticTask = activeAutomaticTaskRef.current;
    const runFinished = (status === "ready" || status === "error") && (previousStatus === "submitted" || previousStatus === "streaming");
    if (!historyReady || !runFinished || !automaticTask?.workflowTarget) return;
    activeAutomaticTaskRef.current = null;
    if (status === 'error') {
      setPendingTask(readPendingEngineeringAgentTask(activeProjectId));
      return;
    }

    let active = true;
    const continueWorkflow = async () => {
      const pending = readPendingEngineeringAgentTask(activeProjectId);
      if (!pending?.workflowTarget) return;
      const workflow = await getWorkflowSummary();
      if (!active) return;
      const progress = engineeringAgentWorkflowProgress(pending, workflow.statuses, workflow.versions);
      if (progress.complete) {
        clearPendingEngineeringAgentTask(activeProjectId);
        setPendingTask(null);
        return;
      }
      if (progress.blockedStep) {
        setPendingTask(updatePendingEngineeringAgentTask({
          ...pending,
          paused: true,
          lastWorkflowSignature: progress.signature,
        }));
        return;
      }

      setPendingTask(updatePendingEngineeringAgentTask({
        ...pending,
        paused: true,
        lastWorkflowSignature: progress.signature,
        noProgressRuns: (pending.noProgressRuns ?? 0) + 1,
      }));
    };
    void continueWorkflow().catch(() => {
      if (!active) return;
      setPendingTask(readPendingEngineeringAgentTask(activeProjectId));
      setTaskNotice('Der Workflow-Status konnte nicht gelesen werden. Der Auftrag wartet weiterhin auf deinen Start.');
    });
    return () => {
      active = false;
    };
  }, [activeProjectId, historyReady, runTask, status]);

  useEffect(() => {
    const textarea = inputRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`;
  }, [input]);

  function allowRequestedAction(confirmationText = "Bestätigt") {
    if (!historyReady || !confirmationRequest || status !== "ready") return;
    if (confirmationRequest.routingReview) {
      const originalRequest = latestUserRequestBefore(stableMessages, confirmationRequest.messageId);
      persistEngineeringAgentTask(
        [
          "Setze den bestaetigten Engineering-Wizard nach der menschlichen Routing-Freigabe fort.",
          originalRequest ? `Urspruenglicher Auftrag: ${originalRequest}` : "Der urspruengliche Auftrag ist in diesem Agentenverlauf dokumentiert.",
          "Der Auftrag ist am Routing-Freigabezaehler gesperrt. Fahre erst fort, wenn inspect_routing_table.approval_progress.complete true ist. Routing-Freigaben bleiben ausschliesslich beim Menschen.",
          "Pruefe zuerst den aktuellen Workflow- und Routing-Status. Erzeuge danach mit den Simulator-Tools Netzwerk, vollstaendige Parameter, Capacity/Timing, Preflight, eine echte Simulation, Results/Analysis und die abschliessende Intelligence-Bewertung. Beende erst, wenn jede Stufe einen belegten Status besitzt oder ein weiteres menschliches Review zwingend erforderlich ist.",
        ].join("\n\n"),
        "engineering-wizard",
        "routing-approval",
        activeProjectId,
        "data_science_intelligence",
      );
      window.location.assign(withProjectParam("/studio/routing", activeProjectId));
      return;
    }
    const originalRequest = latestUserRequestBefore(stableMessages, confirmationRequest.messageId);
    void sendMessage({
      text: confirmationRequest.recovery
        ? "Setze den zuletzt begonnenen Auftrag jetzt fort. Verwende ausschließlich die bereitgestellten Simulator-Tools und arbeite bis zu einem echten Ergebnis oder einem klar sichtbaren Review-Gate."
        : [
            `Bestaetigt durch Nutzereingabe: ${confirmationText}`,
            originalRequest ? `Urspruenglicher Auftrag: ${originalRequest}` : "Der urspruengliche Auftrag steht im bisherigen Agentenverlauf.",
            "Uebernimm den zuletzt vorgeschlagenen fachlichen Stand jetzt im aktuellen Projekt. Nutze echte Simulator-Tools fuer Engineering-Modell, Routing, Parameter oder Workflow, lies danach den aktuellen Zustand erneut und melde nur tatsaechlich registrierte oder klar am Review-Gate wartende Ergebnisse.",
            "Starte keinen neuen Task und gib keine reine Zustimmung aus.",
          ].join("\n\n"),
    });
  }

  return (
    <div className="eng-agent-chat">
      <button className="button secondary tiny" type="button" disabled={!historyReady || busy}
        onClick={() => submit('Zeige mir deine Fähigkeiten.', [])}>Fähigkeiten und Wizards</button>
      <div className="eng-agent-thread" aria-label="Gesprächsverlauf" ref={threadRef} onScroll={() => {
        const thread = threadRef.current;
        if (!thread) return;
        followBottomRef.current = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 72;
        if (followBottomRef.current) setNewAnswer(false);
      }}>
        {!historyReady && (
          <div className="empty-result" style={{ minHeight: compact ? 90 : 140 }}>
            <span className="spinner" />
            <strong>Verlauf wird geladen</strong>
          </div>
        )}

        {historyReady && stableMessages.length === 0 && (
          <div className="empty-result" style={{ minHeight: compact ? 90 : 140 }}>
            <span className="empty-icon">◇</span>
            <strong>Woran möchtest du arbeiten?</strong>
            <p>Wähle einen Einstieg oder stelle deine eigene Frage. Erst mit „Senden“ beginnt der Assistent.</p>
            <div className="engineering-quick-prompts">{['Architektur erstellen', 'Signal prüfen', 'Trace analysieren', 'Finding bewerten'].map(label => <button key={label} type="button" onClick={() => { chooseMode(label); setInput(label); }}>{label}</button>)}</div>
          </div>
        )}

        {historyReady && stableMessages.length > 0 && <details className="eng-agent-examples">
          <summary>Frage vorbereiten</summary>
          <div className="engineering-quick-prompts">{['Architektur erstellen', 'Signal prüfen', 'Trace analysieren', 'Finding bewerten'].map(label => <button key={label} type="button" onClick={() => { chooseMode(label); setInput(current => current.trim() ? current : label); }}>{label}</button>)}</div>
        </details>}

        {pendingTask && <section className="eng-agent-pending-task" aria-label="Vorbereiteter Auftrag">
          <strong>Vorbereiteter Auftrag</strong>
          <p>Dieser gespeicherte Auftrag wartet auf deinen Start.</p>
          <details><summary>Auftrag ansehen</summary><p>{pendingTask.text}</p></details>
          {pendingTask.gate === 'routing-approval' && !routingApprovalComplete && <p>Die Routing-Freigaben stehen noch aus.</p>}
          <div className="eng-agent-composer-actions">
            <button className="button primary" type="button" disabled={!historyReady || busy || status === 'error' || (pendingTask.gate === 'routing-approval' && !routingApprovalComplete)} onClick={() => { void runTask(pendingTask); }}>Auftrag starten</button>
            <button className="button secondary" type="button" disabled={busy} onClick={() => { clearPendingEngineeringAgentTask(activeProjectId); setPendingTask(null); setTaskNotice(''); }}>Verwerfen</button>
          </div>
        </section>}
        {taskNotice && <p className="notice" role="status">{taskNotice}</p>}

        {stableMessages.length > visibleCount && <button type="button" onClick={() => setVisibleCount(count => count + 20)}>Ältere Nachrichten laden</button>}
        {stableMessages.slice(-visibleCount).map((message) => (
          <div className={`eng-agent-message ${message.role}`} key={message.id}>
            <span aria-hidden="true" className="eng-agent-avatar">{message.role === "user" ? "DU" : "AI"}</span>
            <div className="eng-agent-message-content">
              <span className="eng-agent-role">{message.role === "user" ? "Du" : "Engineering-Agent"}</span>
              <div className="eng-agent-bubble">
                {message.parts.filter((part, index, parts) => part.type !== 'data-engineering' || part.data.type !== 'PROGRESS' ||
                  (!parts.some(item => item.type === 'data-engineering' && !['PROGRESS', 'CONTEXT'].includes(item.data.type)) &&
                  index === parts.findLastIndex(item => item.type === 'data-engineering' && item.data.type === 'PROGRESS'))).map((part, index) => (
                  <MessagePart
                    hideText={message.role === "assistant" && hasCompactEngineeringResult(message.parts)}
                    key={`${message.id}-${index}`}
                    part={part}
                    projectId={activeProjectId}
                    richText={message.role === "assistant"}
                    onAnswer={status === "ready" ? answer => { followBottomRef.current = true; void sendMessage({ text: answer.type === 'SKIP_QUESTION' ? 'Rückfrage übersprungen.' : answer.type === 'FINDING_ACTION' ? 'Maßnahme zum Finding angefordert.' : 'Auswahl bestätigt.' }, { body: { input: answer } }); } : undefined}
                    onRetry={status === 'ready' ? () => { void regenerate({ body: { input: { type: 'RESUME' } } }); } : undefined}
                    onStartCapability={status === 'ready' ? prompt => submit(prompt, []) : undefined}
                  />
                ))}
              </div>
              {message.role === "assistant" && message.id === latestAssistantMessageId && textFromParts(message.parts).trim() && (
                <AgentFeedbackControls
                  messageId={message.id}
                  projectId={activeProjectId}
                  prompt={latestUserRequestBefore(stableMessages, message.id)}
                  response={textFromParts(message.parts).trim()}
                />
              )}
            </div>
          </div>
        ))}

        {busy && (
          <div className="eng-agent-message assistant">
            <span aria-hidden="true" className="eng-agent-avatar">AI</span>
            <div className="eng-agent-message-content">
              <span className="eng-agent-role">Engineering-Agent</span>
              <div className="eng-agent-bubble">
                <span className="spinner" /> {busyLabel}
              </div>
            </div>
          </div>
        )}
      {error && (
        <div className="notice error">
          {agentErrorText(error.message)}{" "}
          <button className="button secondary tiny" onClick={() => regenerate({ body: { input: { type: 'RESUME' } } })} type="button">
            Erneut versuchen
          </button>
        </div>
      )}

      {activityEntries.length > 0 && <AgentActivityLog entries={activityEntries} />}

      {confirmationRequest && (
        <div className="eng-agent-approval">
          <div>
            <strong>Bestätigung erforderlich</strong>
            <span>
              {confirmationRequest.proposalCount > 0
                ? confirmationRequest.routingReview
                  ? confirmationRequest.routingDrafts
                    ? `${confirmationRequest.proposalCount} DRAFT-${confirmationRequest.proposalCount === 1 ? "Route wartet" : "Routen warten"} in der Routing-Tabelle auf Validierung und Freigabe.`
                    : `${confirmationRequest.proposalCount} Routing-${confirmationRequest.proposalCount === 1 ? "Vorschlag wartet" : "Vorschläge warten"} am Review-Gate auf deine Prüfung.`
                  : `${confirmationRequest.proposalCount} ${confirmationRequest.proposalCount === 1 ? "Objekt wartet" : "Objekte warten"} am Review-Gate auf Freigabe.`
                : confirmationRequest.recovery
                  ? "Die letzte Agent-Ausgabe wurde verworfen. Der ursprüngliche Auftrag ist noch offen und kann kontrolliert mit Simulator-Tools fortgesetzt werden."
                : "Der Agent wartet auf deine Freigabe für den vorgeschlagenen nächsten Schritt."}
            </span>
          </div>
          <button className="button primary" disabled={!historyReady || busy} onClick={() => allowRequestedAction()} type="button">
            {confirmationRequest.routingReview ? "Routing öffnen" : confirmationRequest.recovery ? "Fortsetzen" : "Allow"}
          </button>
        </div>
      )}

      </div>
      {newAnswer && <button type="button" className="engineering-new-answer" onClick={() => { const thread = threadRef.current; if (thread) thread.scrollTop = thread.scrollHeight; followBottomRef.current = true; setNewAnswer(false); }}>Neue Antwort anzeigen ↓</button>}
      <AgentChatComposer input={input} setInput={setInput} inputRef={inputRef} ready={historyReady}
        busy={busy} projectId={activeProjectId} onSubmit={submit} />
    </div>
  );
}

type AgentActivityEntry = {
  id: string;
  kind: "request" | "goal" | "assumption" | "tool" | "decision" | "answer" | "status" | "error";
  title: string;
  detail: string;
};

type TaskAttachment = {
  name: string;
  size: number;
  kind: string;
  content?: string;
  originalSha256?: string;
  visionModel?: string;
  previewDataUrl?: string;
  source: "task" | "architecture" | "reference";
  analysisHint: string;
};

const MAX_TASK_ATTACHMENTS = 8;
const SUPPORTED_EVIDENCE_ACCEPT = [
  ".txt",
  ".md",
  ".csv",
  ".json",
  ".svg",
  ".pdf",
  ".docx",
  ".pptx",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
  ".gif",
  ".bmp",
  "text/*",
  "image/*",
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.ms-powerpoint",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
].join(",");

type ChoiceGroup = {
  id: string;
  label: string;
  multi: boolean;
  options: Array<{ id: string; label: string; detail: string; value: string }>;
};

const STATIC_INDUSTRY_DOMAINS: TechnologyDomain[] = [
  { id: "automotive", label: "Automotive", technologies: [] },
  { id: "industrial_automation", label: "Industrial Automation", technologies: [] },
  { id: "robotics_ros", label: "Robotics / ROS 2", technologies: [] },
  { id: "aerospace", label: "Aerospace", technologies: [] },
  { id: "rail", label: "Rail", technologies: [] },
  { id: "marine", label: "Marine / Off-Highway", technologies: [] },
  { id: "building_automation", label: "Building Automation", technologies: [] },
  { id: "energy", label: "Energy & Smart Grid", technologies: [] },
  { id: "process_industry", label: "Process Industry", technologies: [] },
  { id: "embedded_systems", label: "Embedded / Electronics", technologies: [] },
  { id: "iot_wireless", label: "IoT / Edge / Wireless", technologies: [] },
  { id: "generic_networking", label: "Generische Kommunikationsarchitektur", technologies: [] },
  { id: "custom", label: "Custom / Proprietary", technologies: [] },
];

type NetworkArchitectureId = "sensor_ecu_actuator" | "eva" | "ecu_gateway" | "gateway_ecu_segments" | "gateway_direct" | "hybrid_ai" | "gateway_segments_hybrid_ai";

type NetworkArchitectureOption = {
  id: NetworkArchitectureId;
  label: string;
  detail: string;
  diagram: string;
  rules: string;
};

const NETWORK_ARCHITECTURES: NetworkArchitectureOption[] = [
  {
    id: "sensor_ecu_actuator",
    label: "Variante 0 · Sensor-Controller-Aktor",
    detail: "Lokaler Regelkreis ohne Gateway-Pfad: Sensoren liefern an die zuständige Steuerung, die Steuerung bedient Aktoren. Controllerstatus bleibt intern; ausdrücklich gewählte Ausgaben bleiben erhalten.",
    diagram: "Sensor -> Controller -> Aktor",
    rules: "Lokale Funktionskette: Sensoren und Aktoren werden fachlich an den zuständigen Controller gebunden. Es werden keine Gateway-Verbindungen und keine direkten Sensor-/Aktor-Netzpfade angelegt.",
  },
  {
    id: "eva",
    label: "Variante 1 · Einfaches EVA",
    detail: "Eingabe, Verarbeitung und Ausgabe bleiben je System und Controller fachlich zusammengefasst.",
    diagram: "Sensor/Aktor → Controller → Gateway",
    rules: "EVA je Systemrahmen: Sensoren und Eingaben zur Steuerung, Controller-Verarbeitung zu Aktoren und Ausgaben; die Gateway-Anbindung vermittelt nur die Systemkommunikation.",
  },
  {
    id: "ecu_gateway",
    label: "Variante 2 · Controller-vermittelt",
    detail: "Sensoren und Aktoren hängen am zuständigen Controller; der Controller kommuniziert mit dem Gateway.",
    diagram: "Sensor ─┐\n        ├─ Controller ─ Gateway\nAktor ──┘",
    rules: "Sensoren und Aktoren werden ihrem fachlich zuständigen Controller zugeordnet; ausschließlich der Controller bindet den Systemrahmen an das Gateway an.",
  },
  {
    id: "gateway_direct",
    label: "Variante 3 · Gateway-direkt",
    detail: "Sensoren, Controller und Aktoren erhalten jeweils eine direkte Gateway-Anbindung.",
    diagram: "Sensor ─────┐\nController ─┼─ Gateway\nAktor ──────┘",
    rules: "Sensoren, Controller und Aktoren werden als eigenständige Teilnehmer direkt an das Gateway angebunden.",
  },
  {
    id: "gateway_ecu_segments",
    label: "Variante 4 · Gateway-Segmente",
    detail: "Gemeinsame Gateway-Busse gemäß den Teilnehmergrenzen je Bustyp; Sensoren und Aktoren bleiben an der fachlichen Steuerung.",
    diagram: "Sensor/Aktor -> Controller 1 --\\\nSensor/Aktor -> Controller 2 --- Gateway\n... weitere Controller ----/",
    rules: "Segmentierte Gateway-Backbone-Architektur: Sensoren und Aktoren werden fachlich an Controller geführt; pro Gateway-Leitung werden Controller entsprechend der einstellbaren Bus-Teilnehmergrenze als Bussegment gebündelt (Gateway mitgezählt). Das Gateway kennt die Controller-Segmente, legt aber keine Sensor-/Aktor-Direktanbindungen an.",
  },
  {
    id: "hybrid_ai",
    label: "KI-Kombination · Variante 2 + 3",
    detail: "Die KI entscheidet je Teilnehmer zwischen lokaler Controller-Zuordnung und direkter Gateway-Anbindung.",
    diagram: "lokal → Controller ─┐\n                    ├─ Gateway\ndirekt ─────────────┘",
    rules: "Kombination aus Variante 2 und 3: lokale, echtzeit- oder regelungskritische Teilnehmer über den fachlichen Controller; systemweite, zentrale oder hochbandbreitige Teilnehmer direkt über das Gateway.",
  },
  {
    id: "gateway_segments_hybrid_ai",
    label: "Variante 4 + KI 2+3 · Segmente und direkte Teilnehmer",
    detail: "Controller teilen sich begrenzte Gateway-Segmente; geeignete Teilnehmer können nach fachlicher Prüfung direkt am Gateway liegen.",
    diagram: "lokal → Controller ─ Segment ─┐\ndirekt ────────────────────────┴─ Gateway",
    rules: "Kombinierter prüfbarer Entwurf: Controller auf Gateway-Bussegmente gemäß Teilnehmergrenze verteilen. Lokale, zeitkritische Teilnehmer bleiben am zuständigen Controller; ausdrücklich begründete systemweite oder hochbandbreitige Teilnehmer dürfen direkt ans Gateway. Jede direkte Zuordnung und jeder Anschluss benötigt Prüfung vor Übernahme.",
  },
];

function architectureOption(id: NetworkArchitectureId | "") {
  return NETWORK_ARCHITECTURES.find((option) => option.id === id);
}

type AgentWizardContext = {
  engineering_draft_ref?: { draft_id: string; revision: number };
  structured_draft_ref?: { draft_id: string; revision: number };
  agent_prompt?: string;
  attachments: Array<{ kind: string; name: string; size: number; source?: "task" | "architecture" | "reference" }>;
  confirmed_at: string;
  industry: string;
  model_type: string;
  mode: "full" | "can";
  network_architecture?: {
    ai_proposal: string;
    approved: true;
    approved_at: string;
    id: NetworkArchitectureId;
    label: string;
    rules: string;
  };
  notes: string;
  parameters: string;
  process: string[];
  process_ids: string[];
  project_id: string;
  project_name: string;
  resume_count?: number;
  automatic_resume_count?: number;
  run_id: string;
  scope: string[];
  scope_ids: string[];
  task: string;
  technologies: string[];
  hardware_counts?: EngineeringHardwareCounts;
  communication_system_counts?: Array<{ id: string; label: string; recognized: number; count: number }>;
  planned_network_connections?: number;
  system_cluster_assignments?: EquipmentClusterAssignment[];
  topology_cluster_knowledge?: {
    profile: string;
    ruleSummary: string[];
    lessonSummary: string[];
  };
};

type WizardStartPacket = {
  text: string;
  input?: AgentInput;
  command: WizardCommand;
  context: AgentWizardContext;
  target: typeof wizardTargets[number];
  runId: string;
};

function restoredWizardContext(value: unknown, projectId: string): AgentWizardContext | null {
  if (!value || typeof value !== "object") return null;
  const context = value as Record<string, unknown>;
  if (String(context.project_id ?? "") !== projectId || !String(context.run_id ?? "").trim()) return null;
  const strings = (key: string) => Array.isArray(context[key])
    ? (context[key] as unknown[]).filter((item): item is string => typeof item === "string")
    : [];
  const attachments = Array.isArray(context.attachments)
    ? context.attachments.filter((item): item is AgentWizardContext["attachments"][number] => (
      Boolean(item)
      && typeof item === "object"
      && typeof (item as Record<string, unknown>).kind === "string"
      && typeof (item as Record<string, unknown>).name === "string"
      && typeof (item as Record<string, unknown>).size === "number"
    ))
    : [];
  const rawArchitecture = context.network_architecture && typeof context.network_architecture === "object"
    ? context.network_architecture as Record<string, unknown>
    : null;
  const architectureId = rawArchitecture && NETWORK_ARCHITECTURES.some((option) => option.id === rawArchitecture.id)
    ? rawArchitecture.id as NetworkArchitectureId
    : null;
  const draftRef = context.engineering_draft_ref && typeof context.engineering_draft_ref === 'object'
    ? context.engineering_draft_ref as Record<string, unknown> : null;
  const structuredRef = context.structured_draft_ref && typeof context.structured_draft_ref === 'object'
    ? context.structured_draft_ref as Record<string, unknown> : null;
  return {
    structured_draft_ref: structuredRef && typeof structuredRef.draft_id === 'string'
      && typeof structuredRef.revision === 'number' && Number.isSafeInteger(structuredRef.revision) && structuredRef.revision > 0
      ? { draft_id: structuredRef.draft_id, revision: structuredRef.revision } : undefined,
    engineering_draft_ref: draftRef && typeof draftRef.draft_id === 'string' && draftRef.draft_id.trim()
      && typeof draftRef.revision === 'number' && Number.isSafeInteger(draftRef.revision) && draftRef.revision > 0
      ? { draft_id: draftRef.draft_id, revision: draftRef.revision } : undefined,
    agent_prompt: typeof context.agent_prompt === "string" ? context.agent_prompt : undefined,
    attachments,
    confirmed_at: String(context.confirmed_at ?? ""),
    industry: String(context.industry ?? "Aus Projektkontext ableiten"),
    model_type: String(context.model_type ?? context.industry ?? "generic_networking"),
    mode: context.mode === "can" ? "can" : "full",
    network_architecture: architectureId && rawArchitecture?.approved === true ? {
      ai_proposal: String(rawArchitecture.ai_proposal ?? ""),
      approved: true,
      approved_at: String(rawArchitecture.approved_at ?? ""),
      id: architectureId,
      label: String(rawArchitecture.label ?? architectureOption(architectureId)?.label ?? architectureId),
      rules: String(rawArchitecture.rules ?? architectureOption(architectureId)?.rules ?? ""),
    } : undefined,
    notes: String(context.notes ?? ""),
    parameters: String(context.parameters ?? "Technologie-Defaults verwenden"),
    process: strings("process"),
    process_ids: strings("process_ids"),
    project_id: projectId,
    project_name: String(context.project_name ?? "").trim(),
    resume_count: Number.isFinite(Number(context.resume_count)) ? Math.max(0, Number(context.resume_count)) : 0,
    automatic_resume_count: Number.isFinite(Number(context.automatic_resume_count)) ? Math.max(0, Number(context.automatic_resume_count)) : 0,
    run_id: String(context.run_id),
    scope: strings("scope"),
    scope_ids: strings("scope_ids"),
    task: String(context.task ?? "Engineering-Auftrag"),
    technologies: strings("technologies"),
    hardware_counts: context.hardware_counts && typeof context.hardware_counts === "object"
      ? {
          gateways: Number((context.hardware_counts as Record<string, unknown>).gateways ?? 0),
          ecus: Number((context.hardware_counts as Record<string, unknown>).ecus ?? 0),
          sensors: Number((context.hardware_counts as Record<string, unknown>).sensors ?? 0),
          actuators: Number((context.hardware_counts as Record<string, unknown>).actuators ?? 0),
        }
      : undefined,
    communication_system_counts: Array.isArray(context.communication_system_counts)
      ? context.communication_system_counts
        .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
        .map((item) => ({
          id: String(item.id ?? ""),
          label: String(item.label ?? item.id ?? ""),
          recognized: Number(item.recognized ?? 0),
          count: Number(item.count ?? 0),
        }))
        .filter((item) => item.id && item.label && Number.isFinite(item.count))
      : undefined,
    planned_network_connections: Number.isFinite(Number(context.planned_network_connections))
      ? Number(context.planned_network_connections)
      : undefined,
    system_cluster_assignments: Array.isArray(context.system_cluster_assignments)
      ? context.system_cluster_assignments
        .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
        .map((item) => ({
          cluster_id: String(item.cluster_id ?? ""),
          label: String(item.label ?? ""),
          selected: item.selected !== false,
          network_id: String(item.network_id ?? ""),
          network_label: String(item.network_label ?? item.network_id ?? ""),
          bus_name: String(item.bus_name ?? ""),
          devices: Number(item.devices ?? 0),
          counts: item.counts && typeof item.counts === "object" ? item.counts as Record<string, number> : {},
          evidence: Array.isArray(item.evidence) ? item.evidence.filter((value): value is string => typeof value === "string") : [],
          tree: Array.isArray(item.tree) ? item.tree as EquipmentClusterAssignment["tree"] : undefined,
          unassigned: Array.isArray(item.unassigned) ? item.unassigned as EquipmentClusterAssignment["unassigned"] : undefined,
          functional_routes: Array.isArray(item.functional_routes) ? item.functional_routes as EquipmentClusterAssignment["functional_routes"] : undefined,
          hmi_routes: Array.isArray(item.hmi_routes) ? item.hmi_routes as EquipmentClusterAssignment["hmi_routes"] : undefined,
          validation: item.validation && typeof item.validation === "object"
            ? item.validation as EquipmentClusterAssignment["validation"]
            : undefined,
        }))
        .filter((item) => item.cluster_id && item.label)
      : undefined,
    topology_cluster_knowledge: context.topology_cluster_knowledge && typeof context.topology_cluster_knowledge === "object"
      ? {
        profile: String((context.topology_cluster_knowledge as Record<string, unknown>).profile ?? "generic"),
        ruleSummary: Array.isArray((context.topology_cluster_knowledge as Record<string, unknown>).ruleSummary)
          ? ((context.topology_cluster_knowledge as Record<string, unknown>).ruleSummary as unknown[]).filter((item): item is string => typeof item === "string")
          : [],
        lessonSummary: Array.isArray((context.topology_cluster_knowledge as Record<string, unknown>).lessonSummary)
          ? ((context.topology_cluster_knowledge as Record<string, unknown>).lessonSummary as unknown[]).filter((item): item is string => typeof item === "string")
          : [],
      }
      : undefined,
  };
}

const WIZARD_CONTEXT_STORAGE_PREFIX = "networkis:engineering-wizard-status:";

function takeLegacyWizardContext(projectId: string) {
  if (typeof window === "undefined") return null;
  try {
    const storageKey = `${WIZARD_CONTEXT_STORAGE_PREFIX}${projectId}`;
    const stored = window.localStorage.getItem(storageKey);
    window.localStorage.removeItem(storageKey);
    return restoredWizardContext(
      JSON.parse(stored ?? "null"),
      projectId,
    );
  } catch {
    return null;
  }
}

type AgentPerformanceSample = {
  ai?: {
    provider: string;
    local_model: string;
    local_fast_model: string;
    local_model_loaded: boolean;
  };
  cpu_percent: number;
  frontend_rss_mb: number;
  host_metrics_available: boolean;
  gpu: null | { utilization_percent: number; memory_used_mb: number; memory_total_mb: number };
  memory_percent: number;
  memory_total_mb: number;
  memory_used_mb: number;
  ollama: Array<{ name: string; size_mb: number; vram_mb: number }>;
  sampled_at: string;
  source: "windows-host" | "container-runtime";
};


const WORKFLOW_PROGRESS_BY_STATUS: Record<WorkflowStatus, number> = {
  EMPTY: 0,
  IN_PROGRESS: 50,
  COMPLETE: 100,
  WARNING: 85,
  ERROR: 40,
  APPROVED: 100,
  OUTDATED: 60,
};

const WORKFLOW_STATUS_LABEL: Record<WorkflowStatus, string> = {
  EMPTY: "Leer",
  IN_PROGRESS: "In Arbeit",
  COMPLETE: "Vollständig",
  WARNING: "Warnung",
  ERROR: "Fehler",
  APPROVED: "Freigegeben",
  OUTDATED: "Veraltet",
};

type WorkflowDisplayStatus = WorkflowStatus | "BLOCKED" | "REVIEW_REQUIRED";

const WORKFLOW_DISPLAY_STATUS_LABEL: Record<WorkflowDisplayStatus, string> = {
  REVIEW_REQUIRED: "Vorschlag geprüft · Freigabe offen",
  ...WORKFLOW_STATUS_LABEL,
  BLOCKED: "Angehalten",
};

const WORKFLOW_STEP_HREF: Record<WorkflowStepId, string> = {
  engineering_model: "/studio/engineering",
  routing: "/studio/routing",
  network_editor: "/studio?mode=network",
  parameters: "/studio?mode=parameters",
  capacity_timing: "/studio/capacity",
  validation: "/studio/validation",
  simulation: "/studio/simulation",
  results_analysis: "/studio/results",
  data_science_intelligence: "/studio/intelligence",
};

function wizardStepProgress(status: WorkflowStatus) {
  return WORKFLOW_PROGRESS_BY_STATUS[status];
}

function useSymbolicParameterProgress(runId: string, target: number, animate: boolean) {
  const [progress, setProgress] = useState(0);
  const current = useRef({ runId, value: 0 });

  useEffect(() => {
    if (current.current.runId !== runId) current.current = { runId, value: 0 };
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const from = current.current.value;
    const started = window.performance.now();
    let frame = 0;
    const update = (value: number) => {
      current.current.value = value;
      setProgress(value);
    };
    const tick = (now: number) => {
      update(symbolicProgressAt(from, target, now - started));
      if (now - started < 1600) frame = window.requestAnimationFrame(tick);
    };
    const finish = () => {
      if (!motion.matches) return;
      window.cancelAnimationFrame(frame);
      update(target);
    };
    if (!animate || motion.matches || from === target) update(target);
    else {
      update(from);
      frame = window.requestAnimationFrame(tick);
    }
    motion.addEventListener("change", finish);
    return () => {
      window.cancelAnimationFrame(frame);
      motion.removeEventListener("change", finish);
    };
  }, [runId, target, animate]);

  return progress;
}

async function readWizardPerformance(projectId: string, runId: string, step: string) {
  const query = new URLSearchParams({ projectId, runId, step });
  const response = await fetch(`/api/agent/diagnostics?${query}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`Auslastung konnte nicht gelesen werden (${response.status}).`);
  return response.json() as Promise<AgentPerformanceSample>;
}

function ClusterUnassignedReview({
  busy,
  clusterId,
  clusterLabel,
  controllerOptions,
  leaves,
  onAssign,
  onOpenLeaf,
  ownerSelections,
  renderDeviceControls,
  warningFor,
}: {
  busy: boolean;
  clusterId: string;
  clusterLabel: string;
  controllerOptions: Array<{ hardware_name: string }>;
  leaves: NonNullable<EquipmentClusterAssignment["unassigned"]>;
  onAssign: (owners: Record<string, string>) => void;
  onOpenLeaf: (name: string, target: string) => void;
  ownerSelections: Record<string, string>;
  renderDeviceControls: (name: string) => React.ReactNode;
  warningFor: (name: string) => string;
}) {
  const [selections, setSelections] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const allSelected = leaves.length > 0 && leaves.every((leaf) => selections.includes(leaf.name));

  return (
    <details className="agent-cluster-unassigned" open>
      <summary>Ungeklärte Controller-Zuordnung · {leaves.length}</summary>
      <div className="agent-cluster-batch-toolbar">
        <label className="agent-cluster-select-all">
          <input
            aria-label={`${clusterLabel}: alle ungeklärten Teilnehmer auswählen`}
            checked={allSelected}
            disabled={busy}
            onChange={(event) => setSelections(event.target.checked ? leaves.map((leaf) => leaf.name) : [])}
            type="checkbox"
          />
          <span>{allSelected ? "Alle ausgewählt" : "Alle auswählen"}</span>
        </label>
        <strong>{selections.length} ausgewählt</strong>
        <select
          aria-label={`${clusterLabel}: Controller für Mehrfachauswahl`}
          disabled={busy || !controllerOptions.length}
          onChange={(event) => setTarget(event.target.value)}
          value={target}
        >
          <option value="">Controller auswählen …</option>
          {controllerOptions.map((ecu) => <option key={ecu.hardware_name} value={ecu.hardware_name}>{ecu.hardware_name}</option>)}
        </select>
        <button
          disabled={busy || !target || selections.length === 0}
          onClick={() => {
            onAssign(Object.fromEntries(selections.map((name) => [name, target])));
            setSelections([]);
            setTarget("");
          }}
          type="button"
        >Auswahl zuordnen</button>
      </div>
      <ul>{leaves.map((leaf) => (
        <li id={`cluster-participant-${encodeURIComponent(clusterId)}-${encodeURIComponent(leaf.name)}`} tabIndex={-1} data-warning={Boolean(warningFor(leaf.name)) || undefined} className={selections.includes(leaf.name) ? "selected" : ""} key={`${clusterId}:${leaf.deviceType}:${leaf.name}`}>
          <input
            aria-label={`${leaf.name} für Mehrfachzuordnung auswählen`}
            checked={selections.includes(leaf.name)}
            disabled={busy}
            onChange={(event) => setSelections((current) => event.target.checked ? [...current, leaf.name] : current.filter((name) => name !== leaf.name))}
            type="checkbox"
          />
          <span title={`${equipmentTermMeaning(leaf.name).english} / ${equipmentTermMeaning(leaf.name).german}`}>{leaf.name}<small>{leaf.reason}</small><small>EN: {equipmentTermMeaning(leaf.name).english} · DE: {equipmentTermMeaning(leaf.name).german}</small>{warningFor(leaf.name) && <small className="agent-participant-warning">⚠ {warningFor(leaf.name)}</small>}</span>
          {renderDeviceControls(leaf.name)}
          <button
            aria-label={`${leaf.name}: Controller-Zuordnung öffnen`}
            className="agent-unassigned-owner-button"
            disabled={busy || !controllerOptions.length}
            onClick={() => onOpenLeaf(leaf.name, ownerSelections[leaf.name] ?? "")}
            type="button"
          >{ownerSelections[leaf.name] || "Einzeln zuordnen …"}</button>
        </li>
      ))}</ul>
    </details>
  );
}

export function EngineeringAgentWizard({
  busy,
  mode,
  onFinish,
  registerCloseGuard,
  title,
}: {
  busy: boolean;
  mode: "full" | "can";
  onFinish?: () => void;
  registerCloseGuard?: (guard: (() => Promise<void>) | null) => void;
  title: string;
}) {
  const [domains, setDomains] = useState<TechnologyDomain[]>(STATIC_INDUSTRY_DOMAINS);
  const [catalogLoaded, setCatalogLoaded] = useState(false);
  const [catalogError, setCatalogError] = useState('');
  const [catalogReload, setCatalogReload] = useState(0);
  const [step, setStep] = useState(0);
  const stepNavigationIntentRef = useRef(0);
  const [projectName, setProjectName] = useState("");
  const projectNameBaselineRef = useRef('');
  const [selectedIndustry, setSelectedIndustry] = useState("custom");
  const [selectedTechnologies, setSelectedTechnologies] = useState<string[]>([]);
  const manualTechnologyScopeRef = useRef('');
  const [networkArchitecture, setNetworkArchitecture] = useState<NetworkArchitectureId | "">("sensor_ecu_actuator");
  const manualNetworkArchitectureRef = useRef(false);
  const [architectureAiProposal, setArchitectureAiProposal] = useState("");
  const [scope, setScope] = useState<string[]>(SCOPE_GROUP.options.map((option) => option.id));
  const [process, setProcess] = useState<string[]>(PROCESS_GROUP.options.map((option) => option.id));
  const [parameterMode, setParameterMode] = useState<"defaults" | "custom">("defaults");
  const [customParameters, setCustomParameters] = useState({
    bitrate: "",
    payload: "",
    cycleMs: "",
    samplePoint: "",
  });
  const [notes, setNotes] = useState("");
  const [taskText, setTaskText] = useState("");
  const [intakeRequirement, setIntakeRequirement] = useState<string | null>(null);
  const [linkedDraftId, setLinkedDraftId] = useState('');
  const [linkedDraftStatus, setLinkedDraftStatus] = useState<ProjectDraftStatus | null>(null);
  const draftStartRef = useRef(false);
  const [taskFiles, setTaskFiles] = useState<TaskAttachment[]>([]);
  // Browser File objects stay local until explicitly read; selection is not persisted.
  const [pendingTaskFiles, setPendingTaskFiles] = useState<File[]>([]);
  const [taskAttachmentError, setTaskAttachmentError] = useState('');
  const [readingTaskAttachments, setReadingTaskAttachments] = useState(false);
  const taskAttachmentRequest = useRef<AbortController | null>(null);
  const [documentIntakeBusy, setDocumentIntakeBusy] = useState(false);
  const documentRequestRef = useRef<AbortController | null>(null);
  const referenceRequestRef = useRef<AbortController | null>(null);
  const documentAttemptRef = useRef('');
  const sourcePlanAttemptRef = useRef<{ signature: string; project: string; mode: string } | null>(null);
  const [documentIntakeProgress, setDocumentIntakeProgress] = useState('');
  const [documentIntakeError, setDocumentIntakeError] = useState('');
  const [documentIntake, setDocumentIntake] = useState<{ source: string; project: string; proposal: DocumentIntakeProposal } | null>(null);
  const [equipmentEdits, setEquipmentEdits] = useState<{ source: string; values: Partial<Record<keyof EngineeringHardwareCounts, string>> }>({ source: "", values: {} });
  const [communicationSystemEdits, setCommunicationSystemEdits] = useState<{ source: string; values: Record<string, string> }>({ source: "", values: {} });
  const [equipmentClusterEdits, setEquipmentClusterEdits] = useState<{
    source: string;
    values: Record<string, {
      selected?: boolean;
      networkId?: string;
      busName?: string;
      owners?: Record<string, string>;
      verdicts?: Record<string, boolean>;
      branchTargets?: Record<string, string>;
      hmiSignals?: Record<string, boolean>;
      functionalSignals?: Record<string, boolean>;
    }>;
  }>({ source: "", values: {} });
  const [clusterReviewDialog, setClusterReviewDialog] = useState<null | {
    kind: "leaf" | "branch";
    clusterId: string;
    name: string;
    target: string;
  }>(null);
  const [activeEquipmentClusterId, setActiveEquipmentClusterId] = useState("");
  const [projectId] = useState(() => readActiveProjectId());
  const stepNavigationContextRef = useRef({ projectId, mode });
  if (stepNavigationContextRef.current.projectId !== projectId || stepNavigationContextRef.current.mode !== mode) {
    stepNavigationContextRef.current = { projectId, mode };
    stepNavigationIntentRef.current += 1;
  }
  useEffect(() => () => { stepNavigationIntentRef.current += 1; }, []);
  const [acceptedDomainMismatch, setAcceptedDomainMismatch] = useState("");
  const [reviewedDocument, setReviewedDocument] = useState<{ source: string; project: string; mode: typeof mode; equipment: ReviewedDocumentEquipment } | null>(null);
  const [documentAnswers, setDocumentAnswers] = useState<{ source: string; project: string; values: Record<string, string> }>({ source: '', project: '', values: {} });
  const [documentTechnologyAnswers, setDocumentTechnologyAnswers] = useState<{ source: string; project: string; mode: typeof mode; values: Record<string, DocumentTechnologyDecision> }>({ source: '', project: '', mode, values: {} });
  const [documentMinimum, setDocumentMinimum] = useState(false);
  const [documentFunctions, setDocumentFunctions] = useState<{ source: string; project: string; values: Record<string, string> }>({ source: '', project: '', values: {} });
  const [documentRoles, setDocumentRoles] = useState<{ source: string; project: string; values: Record<string, string> }>({ source: '', project: '', values: {} });
  const [referenceExample, setReferenceExample] = useState(false);
  const [referenceClarification, setReferenceClarification] = useState('');
  const [referenceBusy, setReferenceBusy] = useState(false);
  const [referenceProgress, setReferenceProgress] = useState('');
  const [referenceError, setReferenceError] = useState('');
  const [referenceDesign, setReferenceDesign] = useState<{ signature: string; project: string; mode?: string; record: ReferenceDesignRecord } | null>(null);
  const [referenceOriginDraft, setReferenceOriginDraft] = useState<ValueOriginDraft>(emptyValueOriginDraft);
  const [draftStorageError, setDraftStorageError] = useState('');
  const [draftSaveState, setDraftSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [resumePassive, setResumePassive] = useState(false);
  const [localRecoveryAvailable, setLocalRecoveryAvailable] = useState(false);
  const restoredDocumentSourceBaselineRef = useRef<RestoredDocumentSourceIdentity | null>(null);
  const restoredDocumentSourceEditIntentRef = useRef<RestoredDocumentSourceEditIntent | null>(null);
  const restoredIntakeFailures = useRef<{
    source: string; documentError: string; referenceSignature: string; referenceError: string; project: string; mode: string;
  } | null>(null);
  type PersistedIntake = {
    taskText: string; notes: string; taskFiles: TaskAttachment[]; step: number;
    selectedIndustry: string; selectedTechnologies: string[]; networkArchitecture: NetworkArchitectureId | '';
    manualTechnologyScope: string; manualNetworkArchitecture: boolean;
    acceptedDomainMismatch: string; equipmentEdits: typeof equipmentEdits;
    communicationSystemEdits: typeof communicationSystemEdits;
    equipmentClusterEdits: typeof equipmentClusterEdits;
    documentIntake: typeof documentIntake; reviewedDocument: typeof reviewedDocument;
    documentAnswers: typeof documentAnswers; documentTechnologyAnswers?: typeof documentTechnologyAnswers; documentFunctions: typeof documentFunctions;
    documentRoles: typeof documentRoles; documentMinimum: boolean;
    referenceExample: boolean; referenceClarification: string;
    architectureAiProposal?: string; parameterMode?: typeof parameterMode; customParameters?: typeof customParameters;
    documentIntakeError?: string; referenceError?: string; referenceSignature?: string;
    referenceDesign?: typeof referenceDesign; referenceOriginDraft?: ValueOriginDraft; scope?: string[]; process?: string[];
    projectName?: string; projectNameBaseline?: string; linkedDraftId?: string;
  };
  const intakeStore = useMemo(() => new WizardIntakeStore<PersistedIntake>(projectId, mode), [projectId, mode]);
  const localRecoverySelectionRef = useRef<PersistedIntake | null>(null);
  const intakeSnapshotRef = useRef<PersistedIntake | null>(null);
  const intakeTimerRef = useRef<number | null>(null);
  const primaryFiles = taskFiles.filter(file => file.source !== 'reference');
  const referenceFiles = taskFiles.filter(file => file.source === 'reference');
  const originalTaskSource = `${taskText}\n${primaryFiles.map(formatTaskAttachment).join("\n")}`;
  const documentSourceIdentity = documentRequestSource(taskText, primaryFiles.map(formatTaskAttachment));
  const currentRestoredDocumentSource = { projectId, mode, source: documentSourceIdentity };
  const restoredSourceEditIsCurrent = restoredDocumentSourceEditIsCurrent(
    restoredDocumentSourceBaselineRef.current, restoredDocumentSourceEditIntentRef.current, currentRestoredDocumentSource);
  useEffect(() => {
    restoredDocumentSourceBaselineRef.current = null;
    restoredDocumentSourceEditIntentRef.current = null;
    return () => {
      restoredDocumentSourceBaselineRef.current = null;
      restoredDocumentSourceEditIntentRef.current = null;
    };
  }, [projectId, mode]);
  useEffect(() => () => {
    taskAttachmentRequest.current?.abort();
    taskAttachmentRequest.current = null;
  }, [projectId]);
  const currentDocumentProposal = pendingTaskFiles.length === 0 && documentIntake?.source === documentSourceIdentity && documentIntake.project === projectId ? documentIntake.proposal : null;
  const activeDocumentEquipment = pendingTaskFiles.length === 0 && reviewedDocument?.source === documentSourceIdentity && reviewedDocument.project === projectId && reviewedDocument.mode === mode ? reviewedDocument.equipment : null;
  const referenceEquipment = activeDocumentEquipment ? {
    ...activeDocumentEquipment,
    function_assignments: { ...activeDocumentEquipment.function_assignments,
      ...(documentFunctions.source === documentSourceIdentity && documentFunctions.project === projectId ? documentFunctions.values : {}) },
  } : null;
  const sourceTask = originalTaskSource + (referenceEquipment ? `\n${DOCUMENT_EQUIPMENT_MARKER}${JSON.stringify(referenceEquipment)}` : '');
  const referenceInput = { project: projectId, mode, originalSource: originalTaskSource, equipment: referenceEquipment,
    parts: [notes, referenceFiles, referenceClarification, referenceExample, equipmentEdits, communicationSystemEdits, selectedIndustry,
      manualTechnologyScopeRef.current ? selectedTechnologies : null,
      manualNetworkArchitectureRef.current ? networkArchitecture : null] };
  const referenceSignature = referenceInputSignature(referenceInput);
  useEffect(() => () => { documentRequestRef.current?.abort(); }, [documentSourceIdentity, projectId]);
  useEffect(() => () => { referenceRequestRef.current?.abort(); }, [referenceSignature, projectId]);
  useEffect(() => {
    const restored = restoredIntakeFailures.current;
    setDocumentIntakeError(restored?.source === documentSourceIdentity ? restored.documentError : '');
    if (restored) restored.documentError = '';
  }, [documentSourceIdentity, projectId]);
  useEffect(() => {
    const changedProject = () => {
      if (readActiveProjectId() !== projectId) {
        documentRequestRef.current?.abort();
        referenceRequestRef.current?.abort();
      }
    };
    window.addEventListener(SETTINGS_EVENT, changedProject);
    return () => {
      window.removeEventListener(SETTINGS_EVENT, changedProject);
      documentRequestRef.current?.abort(); documentRequestRef.current = null;
      referenceRequestRef.current?.abort(); referenceRequestRef.current = null;
    };
  }, [projectId]);
  const currentReference = (referenceExample || referenceDesign?.record.request.mode === 'REAL_PROJECT')
    && referenceDesign?.project === projectId && referenceSignatureMatches(referenceDesign.signature, referenceInput, { project: referenceDesign.project, mode: referenceDesign.mode ?? '' }) ? referenceDesign.record : null;
  const acceptedReference = currentReference?.status === 'ACCEPTED' && !legacyValueOriginReviewRequired(currentReference) ? currentReference : null;
  const referenceMarker = acceptedReference ? referenceDesignMarker(acceptedReference) : '';
  const taskSource = sourceTask + (referenceMarker ? '\n' + referenceMarker : '');
  const documentQuestions = documentDeviceQuestions(originalTaskSource, currentDocumentProposal);
  const activeDocumentAnswers = documentAnswers.source === documentSourceIdentity && documentAnswers.project === projectId ? documentAnswers.values : {};
  const activeDocumentRoles = documentRoles.source === documentSourceIdentity && documentRoles.project === projectId ? documentRoles.values : {};
  const activeDocumentTechnologyAnswers = documentTechnologyAnswers.source === documentSourceIdentity && documentTechnologyAnswers.project === projectId && documentTechnologyAnswers.mode === mode ? documentTechnologyAnswers.values : {};
  const activeDocumentFunctions = { ...(activeDocumentEquipment?.function_assignments ?? {}), ...(documentFunctions.source === documentSourceIdentity && documentFunctions.project === projectId ? documentFunctions.values : {}) };
  function adoptDocumentEquipment() {
    try {
      const equipment = reviewDocumentEquipment(documentSourceIdentity, currentDocumentProposal, activeDocumentAnswers, documentMinimum, activeDocumentRoles, { ...documentScopedFunctionAssignments, ...activeDocumentFunctions }, projectId, activeDocumentTechnologyAnswers);
      setReviewedDocument({ source: documentSourceIdentity, project: projectId, mode, equipment });
      setDocumentIntakeError('');
    } catch (error) { setDocumentIntakeError(error instanceof Error ? error.message : 'Dokumentangaben konnten nicht übernommen werden.'); }
  }
  function documentReviewControls() {
    return <>
          {(activeStepId === 'project' || documentAnalysisRequired) && !currentDocumentProposal && !documentIntakeBusy && !documentIntakeError && <button type="button" className="button secondary" disabled={effectiveBusy || !taskReady || !!taskAttachmentError || pendingTaskFiles.length > 0}
            onClick={() => { if (!confirmBasisCountsForSource('devices')) return; if (documentAnalysisRequired) void reviewDocumentWithQwen(); else void navigateQuestionnaireStep(1); }}>{documentAnalysisRequired ? 'Quelle übernehmen und analysieren' : 'Quelle übernehmen'}</button>}
          {(documentIntakeError || currentDocumentProposal) && <button className="button secondary" type="button" disabled={effectiveBusy || !taskReady || !!taskAttachmentError || pendingTaskFiles.length > 0}
            onClick={() => { if (confirmBasisCountsForSource('devices')) void reviewDocumentWithQwen(); }}>Dokument erneut prüfen</button>}
          {documentIntakeBusy && <p role="status">{documentIntakeProgress} <button className="button secondary tiny" type="button"
            onClick={() => { documentRequestRef.current?.abort(); setDocumentIntakeError('Dokumentauswertung abgebrochen.'); }}>Abbrechen</button></p>}
          {documentIntakeError && <p className="notice error" role="alert">{documentIntakeError}</p>}
          {currentDocumentProposal && !activeDocumentEquipment && <section className="agent-cluster-review agent-source-review" aria-label="KI-Dokumentvorschlag">
            <h3>Lokaler Dokumentvorschlag zur Prüfung</h3>
            <p>{currentDocumentProposal.interpretation.summary}</p>
            <p>{currentDocumentProposal.model} · vollständige Quelle ({currentDocumentProposal.source_chars.toLocaleString('de-DE')} Zeichen). Es wurde kein Modell geändert.</p>
            {currentDocumentProposal.technology_evidence_expansion === 'DETERMINISTIC_SOURCE_GROUNDING' && <p>Alle passenden registrierten Technikbelege wurden deterministisch aus den validierten Originalquellen ergänzt; das ist keine zusätzliche Modellbehauptung.</p>}
            <details><summary>Erkannte Aussagen und Quellen</summary><ul>
              {currentDocumentProposal.interpretation.components.map((item, index) => <li key={index} data-document-kind={item.kind} data-document-role={item.role}>
                <strong>{item.name}</strong> · {({ INSTANCE: 'konkretes Gerät', CATEGORY: 'Gerätekategorie ohne Stückzahl', FUNCTION: 'Funktion', REQUIREMENT: 'Anforderung' })[item.kind]}
                {item.quantity !== null && ' · Anzahl ' + item.quantity}{item.source_context?.length ? <p>Kontext: {item.source_context.join(' / ')}</p> : null}<blockquote>{item.source_quote}</blockquote>
              </li>)}
              {currentDocumentProposal.interpretation.technologies.map((item, index) => <li key={'technology-' + index}>
                {item.name} · {({ TRANSPORT: 'Kommunikationstechnik', DEVICE_ALIAS: 'Gerätekürzel', UNRESOLVED: 'Technik noch offen' })[item.kind]}{item.source_context?.length ? <small>Kontext: {item.source_context.join(' / ')}</small> : null}<blockquote>{item.source_quote}</blockquote>
              </li>)}
            </ul></details>
            <h4>Entwurfsidee</h4><p style={{ whiteSpace: 'pre-wrap' }}>{currentDocumentProposal.interpretation.proposed_task}</p>
            {!!currentDocumentProposal.project_comparison?.observations.length && (
              <details>
                <summary>Abgleich mit dem Projektstand bei der Analyse</summary>
                <p>Modellrevision {currentDocumentProposal.project_comparison.model_revision.slice(0, 12)}</p>
                <ul>{currentDocumentProposal.project_comparison.observations.map(item => (
                  <li key={item.fact_id}><strong>{item.name}</strong> · {{
                    MATCH: 'Passendes Objekt im Projektstand', CONFLICT: 'Identität oder Geräteart prüfen',
                    UNMATCHED: 'Kein eindeutiges Gegenstück gefunden',
                  }[item.status]}{item.objects.length > 0 && ` · ${item.objects.map(object => object.name).join(', ')}`}</li>
                ))}</ul>
              </details>
            )}
            {currentDocumentProposal.interpretation.assumptions.length > 0 && <><h4>Annahmen zur Prüfung</h4><ul>{currentDocumentProposal.interpretation.assumptions.map((item, index) => <li key={index}>{item}</li>)}</ul></>}
            {currentDocumentProposal.interpretation.open_questions.length > 0 && <><h4>Offene Angaben</h4><ul>{currentDocumentProposal.interpretation.open_questions.map((item, index) => <li key={index}>{item}</li>)}</ul></>}
            {currentDocumentProposal.quantity_analysis && <section aria-label="Quellengebundene Gerätemengen">
              <h4>Gerätemengen aus der Quelle</h4>
              <table><thead><tr><th>Geräteart</th><th>Anzahl</th></tr></thead><tbody>
                {Object.entries(currentDocumentProposal.quantity_analysis.roles).map(([role, state]) => <tr key={role}>
                  <th>{documentQuantityRoleLabel(role)}</th><td>{state.state === 'KNOWN' ? state.quantity : state.state === 'CONFLICT' ? 'Widersprüchliche Angaben' : 'Offen'}</td>
                </tr>)}
              </tbody></table>
              {currentDocumentProposal.quantity_analysis.questions.map(question => <fieldset key={question.id} className="agent-device-choice">
                <legend>{documentQuantityRoleLabel(question.role)}: Mengenbelege prüfen</legend>
                {question.kind === 'QUANTITY_SCOPE_UNKNOWN' ? <p role="alert">Der Bezug dieser Angaben bleibt offen. Systembereich oder Originalquelle klären und anschließend über den Quellenknopf erneut prüfen.</p>
                  : <p>Alle Originalbelege bleiben erhalten. Wähle die maßgebliche Anzahl und bestätige betroffene Listenmitglieder ausdrücklich.</p>}
                {question.evidence.map(row => <blockquote key={row.id}>{row.quantity} · {(row.source_context_full ?? row.source_context).join(' / ')}<br />{row.source_quote}</blockquote>)}
                {question.kind === 'QUANTITY_CONFLICT' && <>
                  <label>Maßgebliche Quellenangabe<select disabled={effectiveBusy}
                    value={activeDocumentAnswers[`quantity-selected:${question.id}`] ?? ''}
                    onChange={event => setDocumentAnswers({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentAnswers,
                      [`quantity-selected:${question.id}`]: event.target.value, [`quantity-confirm:${question.id}`]: '' } })}>
                    <option value="">Bitte auswählen</option>{question.choices.map((choice, index) => <option key={choice.id} value={choice.id}>
                      {choice.quantity} · {choice.basis === 'COUNTED_MEMBERS' ? 'gezählte Listenmitglieder' : `Quellenangabe ${index + 1}`}
                    </option>)}
                  </select></label>
                  {question.members.map(member => <label key={member.id}>{member.name}<select disabled={effectiveBusy}
                    value={activeDocumentAnswers[`quantity-member:${question.id}:${member.id}`] ?? ''}
                    onChange={event => setDocumentAnswers({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentAnswers,
                      [`quantity-member:${question.id}:${member.id}`]: event.target.value, [`quantity-confirm:${question.id}`]: '' } })}>
                    <option value="">Bitte entscheiden</option><option value="include">In dieser Menge enthalten</option><option value="exclude">Für diese Planung ausschließen</option>
                  </select><small>{member.source_context.join(' / ')}</small><blockquote>{member.source_quote}</blockquote></label>)}
                  <label><input type="checkbox" disabled={effectiveBusy} checked={activeDocumentAnswers[`quantity-confirm:${question.id}`] === 'confirmed'}
                    onChange={event => setDocumentAnswers({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentAnswers,
                      [`quantity-confirm:${question.id}`]: event.target.checked ? 'confirmed' : '' } })} />Diese quellengebundene Mengenentscheidung ausdrücklich bestätigen</label>
                </>}
              </fieldset>)}
            </section>}
            {currentDocumentProposal.technology_conflicts?.map(conflict => <fieldset key={conflict.id} className="agent-device-choice">
              <legend>{conflict.kind === 'QUANTITY_SCOPE_UNKNOWN' ? 'Ungeklärter Quellenbereich' : 'Konflikt in der Quellenmenge'}: {conflict.technology_id}</legend>
              <p role={conflict.kind === 'QUANTITY_SCOPE_UNKNOWN' ? 'alert' : undefined}>{conflict.kind === 'QUANTITY_SCOPE_UNKNOWN'
                ? 'Diese Quellenangaben lassen sich keinem positiv benannten Systembereich zuordnen. Sie bleiben UNKNOWN und können nicht durch eine allgemeine Projektgesamtbestätigung übernommen werden.'
                : 'Die Originalquelle enthält mehrere Angaben. Wähle einen belegten Wert und gib nur die für diese Quellenfrage ausdrücklich verlangten Bestätigungen. Eine Auswahl allein ändert keinen Auftrag.'}</p>
              {conflict.source_scopes?.length ? <p>Gebundene Quellenbereiche: {conflict.source_scopes.map(scope => scope.join(' / ') || 'ohne Überschrift').join(' · ')}</p> : null}
              {conflict.evidence.map(evidence => <div key={evidence.id}>
                {conflict.kind === 'QUANTITY_SCOPE_UNKNOWN' ? <strong>{evidence.quantity} · {evidence.technology_id}</strong> : <label>
                  <input type="radio" name={`technology-${conflict.id}`} value={evidence.id} disabled={effectiveBusy}
                    checked={activeDocumentTechnologyAnswers[conflict.id]?.selected_evidence_id === evidence.id}
                    onChange={() => setDocumentTechnologyAnswers({ source: documentSourceIdentity, project: projectId, mode, values: { ...activeDocumentTechnologyAnswers, [conflict.id]: { ...activeDocumentTechnologyAnswers[conflict.id], selected_evidence_id: evidence.id } } })} />
                  {evidence.quantity} · {evidence.technology_id}
                </label>}
                {evidence.source_context.length ? <small>Kontext: {evidence.source_context.join(' / ')}</small> : null}
                <blockquote>{evidence.source_quote}</blockquote>
              </div>)}
              {conflict.required_confirmations.includes('QUANTITY_MEANING_NETWORK_COUNT') && <label><input type="checkbox" disabled={effectiveBusy}
                checked={activeDocumentTechnologyAnswers[conflict.id]?.quantity_meaning_confirmation === 'NETWORK_COUNT'}
                onChange={event => setDocumentTechnologyAnswers({ source: documentSourceIdentity, project: projectId, mode, values: { ...activeDocumentTechnologyAnswers, [conflict.id]: {
                  ...activeDocumentTechnologyAnswers[conflict.id], selected_evidence_id: activeDocumentTechnologyAnswers[conflict.id]?.selected_evidence_id ?? '',
                  quantity_meaning_confirmation: event.target.checked ? 'NETWORK_COUNT' : undefined,
                } } })} /> Diese mehrdeutige Inventaranzahl bezeichnet Kommunikationsnetze</label>}
              {conflict.required_confirmations.includes('SAME_PROJECT_TOTAL') && <label><input type="checkbox" disabled={effectiveBusy}
                checked={activeDocumentTechnologyAnswers[conflict.id]?.scope_confirmation === 'SAME_PROJECT_TOTAL'}
                onChange={event => setDocumentTechnologyAnswers({ source: documentSourceIdentity, project: projectId, mode, values: { ...activeDocumentTechnologyAnswers, [conflict.id]: {
                  ...activeDocumentTechnologyAnswers[conflict.id], selected_evidence_id: activeDocumentTechnologyAnswers[conflict.id]?.selected_evidence_id ?? '',
                  scope_confirmation: event.target.checked ? 'SAME_PROJECT_TOTAL' : undefined,
                } } })} /> Diese Werte als Gesamtmenge desselben Projekts behandeln</label>}
            </fieldset>)}
            <p>Geräte, Funktionen und Anforderungen werden als getrennte Quellenbefunde in den Wizard übernommen. Fehlende Gerätearten und Stückzahlen klärst du im Geräteumfang. Modelländerungen benötigen weiterhin die normale Prüfung und Freigabe.</p>
            <button className="button secondary" type="button" disabled={effectiveBusy} onClick={adoptDocumentEquipment}>Geprüfte Dokumentangaben übernehmen</button>
            {activeDocumentEquipment && <p role="status">Dokumentangaben im Wizard übernommen. Offene Rückfragen und Anschlüsse bleiben zu prüfen.</p>}
          </section>}
    </>;
  }
  function reviewedDocumentEvidence() {
    if (!activeDocumentEquipment?.facts) return null;
    const counts = documentEvidenceCounts(activeDocumentEquipment);
    return <section className="agent-cluster-review agent-source-review" aria-label="Übernommene Dokumentbefunde">
      <h3>Quellenbefunde im Wizard</h3>
      <p role="status">{counts.total} Befunde übernommen: {counts.devices} Gerätebefunde, {counts.functions} Funktionsbefunde, {counts.requirements} Anforderungsblöcke mit {counts.requirementIds} Anforderungs-IDs.</p>
      <p>Geräteart, Stückzahl und Funktionszuordnung bleiben offen, soweit die Quelle sie nicht festlegt. Anforderungen und Funktionen bleiben mit ihren vollständigen Quellenbelegen im Auftrag erhalten.</p>
      <details><summary>Übernommene Aussagen und Quellen</summary><ul>{activeDocumentEquipment.facts.map((item, index) => <li key={index} data-document-kind={item.kind} data-document-role={item.role}>
        <strong>{item.name}</strong> · {({ INSTANCE: 'Geräteinstanz', CATEGORY: 'Geräteart', FUNCTION: 'Funktion', REQUIREMENT: 'Anforderung' })[item.kind]}
        {item.quantity !== null && ` · Anzahl ${item.quantity}`}
        {item.source_context?.length ? <p>Kontext: {item.source_context.join(' / ')}</p> : null}
        <blockquote>{item.source_quote}</blockquote>
      </li>)}</ul></details>
      {!!activeDocumentEquipment.quantity_questions?.length && <details><summary>Übernommene Geräte-Mengenentscheidungen</summary>
        {activeDocumentEquipment.quantity_questions.map(question => {
          const answer = activeDocumentEquipment.quantity_answers?.find(row => row.question_id === question.id);
          const choice = question.choices.find(row => row.id === answer?.selected_evidence_id);
          return <section key={question.id}><h4>{documentQuantityRoleLabel(question.role)}: {choice?.quantity ?? 'Offen'}</h4>
            {question.evidence.map(row => <blockquote key={row.id}>{row.source_quote}</blockquote>)}
            {question.members.map(member => <p key={member.id}>{member.name}: {answer?.included_member_ids.includes(member.id) ? 'einbezogen' : 'für diese Planung ausgeschlossen'}</p>)}
          </section>;
        })}
      </details>}
      {!!activeDocumentEquipment.technology_conflicts?.length && <details><summary>Übernommene Technologie-Mengenentscheidungen</summary>
        {activeDocumentEquipment.technology_conflicts.map(conflict => {
          const answer = activeDocumentEquipment.technology_answers?.find(item => item.question_id === conflict.id);
          return <section key={conflict.id} aria-label={`Mengenentscheidung ${conflict.technology_id}`}>
            <h4>{conflict.technology_id}: ausdrücklich bestätigte Projektgesamtmenge</h4>
            {conflict.evidence.map(evidence => <blockquote key={evidence.id}>
              {evidence.quantity} · {evidence.source_context.join(' / ')} · {evidence.source_quote}
              {answer?.selected_evidence_id === evidence.id ? ' · ausgewählter Beleg' : ''}
            </blockquote>)}
          </section>;
        })}
      </details>}
    </section>;
  }
  const detectedDomain = useMemo(() => engineeringDomainEvidence(taskSource), [taskSource]);
  const selectedDomainId = canonicalWizardDomain(selectedIndustry);
  const domainMismatch = detectedDomain.domain !== "generic"
    && detectedDomain.domain !== selectedDomainId
    && detectedDomain.confidence >= 0.65;
  const domainMismatchSignature = domainMismatch ? `${selectedDomainId}->${detectedDomain.domain}:${detectedDomain.markers.join("|")}` : "";
  const domainMismatchAccepted = Boolean(domainMismatchSignature && acceptedDomainMismatch === domainMismatchSignature);
  const previewDomain = domainMismatch && !domainMismatchAccepted ? detectedDomain.domain : selectedDomainId;
  // A review updates metadata, not the source specification. Keep all previously
  // reviewed systems/counts while a device's connection or function is clarified.
  const equipmentReviewSource = documentSourceIdentity.trim();
  const recognizedEquipment = useMemo(
    () => extractEngineeringSpecification(taskSource, {}, previewDomain, false, { preview: true, sourceOnly: true }),
    [previewDomain, taskSource],
  );
  const equipmentValues = Object.fromEntries(EQUIPMENT_CATEGORIES.map(({ key }) => [key,
    equipmentEdits.source === equipmentReviewSource && equipmentEdits.values[key] !== undefined
      ? equipmentEdits.values[key]
      : key === 'actuators' && intakeRequirement && /\b(?:aktoren|actuators|ventile|valves)\b/i.test(taskText)
        && recognizedEquipment.targetCounts.actuators === 0 ? '' : String(recognizedEquipment.targetCounts[key]),
  ])) as Record<keyof EngineeringHardwareCounts, string>;
  const unboundEquipmentBasis = equipmentEdits.source !== equipmentReviewSource && Object.keys(equipmentEdits.values).length > 0;
  const equipmentReady = !unboundEquipmentBasis && !taskAttachmentError && Object.values(equipmentValues).every((value) => /^\d+$/.test(value)
    && Number(value) <= 1000) && Object.values(equipmentValues).some((value) => Number(value) > 0);
  const equipmentCounts = Object.fromEntries(EQUIPMENT_CATEGORIES.map(({ key }) => [key, Number(equipmentValues[key])])) as EngineeringHardwareCounts;
  useEffect(() => {
    if (manualNetworkArchitectureRef.current) return;
    setNetworkArchitecture(extractNetworkArchitectureMode(taskSource));
  }, [taskSource]);
  const plannedEquipment = useMemo(
    () => prepareEngineeringSpecification(extractEngineeringSpecification(taskSource, equipmentCounts, previewDomain, false, { preview: true, sourceOnly: true }), taskSource),
    [equipmentCounts.actuators, equipmentCounts.ecus, equipmentCounts.gateways, equipmentCounts.sensors, previewDomain, taskSource],
  );
  const plannedDraft = useMemo(() => engineeringDraftContents(plannedEquipment, activeDocumentEquipment), [plannedEquipment, activeDocumentEquipment]);
  const plannedDraftIndex = useMemo(() => ({
    functions: new Map(plannedDraft.functions.map(row => [row.id, row])),
    messages: new Map(plannedDraft.messages.map(row => [row.id, row])),
    signals: new Map(plannedDraft.signals.map(row => [row.id, row])),
  }), [plannedDraft]);
  const documentFunctionHostChains = plannedEquipment.chains.filter(chain => isEngineeringControllerDevice(chain.device_type) || chain.device_type === 'Gateway');
  const documentFunctionHosts = [...new Set(documentFunctionHostChains.map(chain => chain.hardware_name))];
  const documentFunctionFacts = activeDocumentEquipment?.facts?.filter(fact => fact.kind === 'FUNCTION') ?? [];
  const documentScopedFunctionAssignments = documentSourceFunctionAssignments(currentDocumentProposal?.interpretation.components ?? activeDocumentEquipment?.facts ?? [], documentFunctionHostChains.map(chain => {
    const configuration = (chain.configuration ?? {}) as { source_scoped_functions?: { source_quote: string }[]; document_equipment_evidence?: { source_context?: string[] } };
    return { name: chain.hardware_name, source_context: configuration.document_equipment_evidence?.source_context, duties: configuration.source_scoped_functions ?? [] };
  }));
  const unresolvedDocumentFunctions = acceptedReference ? [] : documentFunctionFacts.filter(fact => !documentFunctionHosts.includes(activeDocumentEquipment?.function_assignments?.[documentFactIdentity(fact)] ?? ''));
  const plannedInventory = new Map(plannedEquipment.chains.map(chain => [chain.hardware_name, chain.device_type]));
  const identifiedCounts = { sensors: 0, actuators: 0, gateways: 0, ecus: 0 };
  for (const type of plannedInventory.values()) {
    if (type === 'SensorController') identifiedCounts.sensors += 1;
    else if (type === 'ActuatorController') identifiedCounts.actuators += 1;
    else if (type === 'Gateway') identifiedCounts.gateways += 1;
    else if (isEngineeringControllerDevice(type)) identifiedCounts.ecus += 1;
  }
  const equipmentIdentityReady = EQUIPMENT_CATEGORIES.every(({ key }) => identifiedCounts[key] === equipmentCounts[key])
    && plannedEquipment.unresolvedInventoryGroups.length === 0;
  const connectionInventory = [...new Map(plannedEquipment.chains.map(chain => [chain.hardware_name, chain])).values()];
  const sensorInventory = connectionInventory.filter(chain => chain.device_type === 'SensorController');
  const namedSensors = sensorInventory.filter(chain => !/^Sensor\d+$/.test(chain.hardware_name));
  // Source quantities are targets, not identities. Only expose known sensors
  // until the source plan has been reviewed and accepted.
  const sensorRowCount = plannedEquipment.sourcePlanningRequired
    ? sensorInventory.length : Math.max(equipmentCounts.sensors || 0, sensorInventory.length);
  const sensorRows = Array.from({ length: plannedEquipment.documentReviewRequired ? 0 : Math.min(1000, sensorRowCount) }, (_, index) => {
    const chain = plannedEquipment.sourcePlanningRequired ? sensorInventory[index]
      : namedSensors[index] ?? sensorInventory.find(item => item.hardware_name === `Sensor${index + 1}`);
    return { name: chain?.hardware_name ?? `Sensor${index + 1}`,
      label: chain?.hardware_name ? `Sensor ${index + 1} · ${chain.hardware_name}` : `Sensor ${index + 1}`,
      measurementLabel: `Sensor ${index + 1}: Messgröße`, chain };
  });
  const resolvedSensorMeasurements = Object.fromEntries(sensorRows.flatMap(({ name, chain }) => {
    const measurement = String(chain?.configuration?.sensor_measurement ?? sensorMeasurement(name, chain?.signal_name)?.id ?? '');
    return measurement ? [[name, measurement]] : [];
  }));
  const unresolvedSensorMeasurements = sensorRows.filter(({ name }) => !resolvedSensorMeasurements[name]);
  const deviceRows = [
    ...connectionInventory.filter(chain => !['SensorController', 'ActuatorController'].includes(chain.device_type)).map(chain => ({ name: chain.hardware_name, label: chain.hardware_name, measurementLabel: '', chain, sensor: false })),
    ...sensorRows.map(row => ({ ...row, sensor: true })),
    ...connectionInventory.filter(chain => chain.device_type === 'ActuatorController').map(chain => ({ name: chain.hardware_name, label: chain.hardware_name, measurementLabel: '', chain, sensor: false })),
  ];
  const deviceRowByName = new Map(deviceRows.map((row) => [row.name, row]));
  const unresolvedConnections = connectionInventory.filter(chain => !chain.interface_type || chain.interface_type === 'Other');
  const commandSource = `${taskSource}\n${notes}`;
  const selectedActuatorCommands = resolvedActuatorCommands(connectionInventory, commandSource);
  const unresolvedCommands = unresolvedActuatorCommands(connectionInventory, commandSource);
  function selectDeviceConnection(name: string, technology: string) {
    setTaskText(current => selectSensorMeasurements(
      selectDeviceConnectionInTask(current, name, technology),
      resolvedSensorMeasurements,
    ));
  }
  function applyConnectionToOpenDevices(technology: string) {
    setTaskText(current => {
      const withConnections = unresolvedConnections.reduce(
        (next, chain) => selectDeviceConnectionInTask(next, chain.hardware_name, technology),
        current,
      );
      return selectSensorMeasurements(withConnections, resolvedSensorMeasurements);
    });
  }
  const [newControllerName, setNewControllerName] = useState('');
  const [controllerAdditionError, setControllerAdditionError] = useState('');
  const controllerExtensionRef = useRef<string | null>(null);
  const extendingController = controllerExtensionRef.current === taskSource;
  function addRequestedController() {
    const name = newControllerName.trim();
    if (!/^[\p{L}\d][\p{L}\d _-]{0,79}$/u.test(name)) {
      setControllerAdditionError('Bitte einen eindeutigen Controllernamen ohne Sonderzeichen eingeben.');
      return;
    }
    if ([...plannedInventory.keys()].some(existing => existing.toLocaleLowerCase() === name.toLocaleLowerCase())) {
      setControllerAdditionError('Dieses Gerät ist bereits vorhanden. Bitte in der Zuordnung auswählen.');
      return;
    }
    const nextText = `${taskText}\nController namens "${name}".`;
    const nextSource = `${nextText}\n${primaryFiles.map(formatTaskAttachment).join("\n")}`;
    controllerExtensionRef.current = nextSource;
    setEquipmentEdits({ source: documentReviewSource(nextSource), values: { ...equipmentValues, ecus: String(Math.max(equipmentCounts.ecus, identifiedCounts.ecus + 1)) } });
    setTaskText(nextText);
    setNewControllerName('');
    setControllerAdditionError('');
  }
  const wizardRunRef = useRef('');
  const requestRevisionRef = useRef<string | undefined>(undefined);
  const pendingCommandRef = useRef<{ signature: string; command: WizardCommand } | null>(null);
  const acceptedOperationsRef = useRef(new Set<string>());
  const workflowEpochRef = useRef(0);
  const commandInFlightRef = useRef(false);
  const startAttemptRef = useRef<WizardStartAttempt | null>(null);
  const wizardStartLifecycleRef = useRef(0);
  const startSubmissionSequenceRef = useRef(0);
  useEffect(() => {
    wizardStartLifecycleRef.current += 1;
    const onSettingsChanged = (event: Event) => {
      const nextProject = (event as CustomEvent<{ activeProject?: unknown }>).detail?.activeProject;
      if (typeof nextProject === 'string' && compactProjectId(nextProject) !== compactProjectId(projectId)) wizardStartLifecycleRef.current += 1;
    };
    const onHistoryChanged = () => {
      if (compactProjectId(readActiveProjectId()) !== compactProjectId(projectId)) wizardStartLifecycleRef.current += 1;
    };
    window.addEventListener(SETTINGS_EVENT, onSettingsChanged);
    window.addEventListener('popstate', onHistoryChanged);
    return () => {
      window.removeEventListener(SETTINGS_EVENT, onSettingsChanged);
      window.removeEventListener('popstate', onHistoryChanged);
      wizardStartLifecycleRef.current += 1;
    };
  }, [projectId, mode]);
  const [learnedEquipmentAssignments, setLearnedEquipmentAssignments] = useState<EquipmentAssignmentLearningSuggestion[]>([]);
  const [assignmentLearningCorpusSize, setAssignmentLearningCorpusSize] = useState(0);
  const [assignmentLearningRevision, setAssignmentLearningRevision] = useState(0);
  const wizardTransport = useMemo(
    () => new DefaultChatTransport({
      api: "/api/agent/chat",
      headers: () => ({ "X-Project-ID": projectId }),
      body: () => ({ context: { ...readAssistantContext(), active_project_id: projectId } }),
    }),
    [projectId],
  );
  const {
    messages: wizardMessages,
    sendMessage: sendWizardMessage,
    stop: stopWizardMessage,
    status: wizardAgentStatus,
    error: wizardAgentError,
  } = useChat<EngineeringAgentUIMessage>({
    id: `engineering-new-project-${projectId}`,
    transport: wizardTransport,
    onData: part => {
      if (part.type !== 'data-engineering') return;
      const receipt = wizardReceipt(part.data, wizardRunRef.current);
      const pending = pendingCommandRef.current?.command;
      if (!receipt || pending?.operation_id !== receipt.operation_id) return;
      acceptedOperationsRef.current.add(receipt.operation_id);
      if (pending.action === 'START') window.sessionStorage.removeItem(projectIntakeKey(projectId));
      workflowEpochRef.current += 1;
      if (!requestRevisionRef.current || requestRevisionRef.current === pending.request_revision || requestRevisionRef.current === receipt.request_revision)
        requestRevisionRef.current = receipt.request_revision;
    },
  });
  const [phase, setPhase] = useState<"questionnaire" | "status">("questionnaire");
  const [wizardPreferencesReady, setWizardPreferencesReady] = useState(false);
  useEffect(() => {
    // Wait for the complete server-owned draft hydration before consuming a
    // persisted failure. A temporary empty equipment render is not an edit.
    const restored = restoredIntakeFailures.current;
    const resolution = referenceFailureForHydratedInput(wizardPreferencesReady, restored, referenceInput);
    if (!wizardPreferencesReady) return;
    setReferenceError(resolution.error);
    if (restored && resolution.consume) restored.referenceError = '';
  }, [referenceSignature, projectId, mode, wizardPreferencesReady]);

  const [wizardRestoreError, setWizardRestoreError] = useState('');
  const [wizardRestoreRevision, setWizardRestoreRevision] = useState(0);
  const projectNameEditRevisionRef = useRef(0);
  const projectNameDirtyRef = useRef(false);
  const projectNameSaveTimerRef = useRef<number | null>(null);
  const projectNameWriteQueueRef = useRef<Promise<void>>(Promise.resolve());
  const [projectNameSaveStatus, setProjectNameSaveStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [projectNameSaveError, setProjectNameSaveError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedAt, setSubmittedAt] = useState(0);
  const [runId, setRunId] = useState("");
  const [submittedContext, setSubmittedContext] = useState<AgentWizardContext | null>(null);
  const [workflow, setWorkflow] = useState<WorkflowState | null>(null);
  const [routingEntries, setRoutingEntries] = useState<RoutingEntry[]>([]);
  const [hardwareItems, setHardwareItems] = useState<EngineeringObject[]>([]);
  const [reviewProposal, setReviewProposal] = useState<EngineeringProposal | null>(null);
  const [reviewActionBusy, setReviewActionBusy] = useState(false);
  const [routingReviewBusy, setRoutingReviewBusy] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [supplementOpen, setSupplementOpen] = useState(false);
  const [supplementText, setSupplementText] = useState("");
  const [supplementBusy, setSupplementBusy] = useState(false);
  const [preflightWarningBusy, setPreflightWarningBusy] = useState(false);
  const [preflightWarningSnapshot, setPreflightWarningSnapshot] = useState<Awaited<ReturnType<typeof getPreflightSnapshot>> | null>(null);
  const [performance, setPerformance] = useState<AgentPerformanceSample | null>(null);
  const [statusError, setStatusError] = useState("");
  const [statusRefreshError, setStatusRefreshError] = useState("");
  const [wizardConversation, setWizardConversation] = useState<ConversationSnapshot['data'] | null>(null);
  const [answeredQuestionKey, setAnsweredQuestionKey] = useState("");
  const questionnaireSteps = useMemo(() => wizardQuestionnaireSteps(mode), [mode]);
  const workflowSignatureRef = useRef("");
  const loggedQuestionRef = useRef("");
  const missingResponseLogRef = useRef(false);
  const missingQuestionSignatureRef = useRef("");
  const wizardErrorRef = useRef("");
  const statusRefreshErrorRef = useRef("");
  const clusterDiagnosticRef = useRef("");
  const automaticRecoveryRef = useRef("");
  const readyContinuationRef = useRef("");
  const selectedDomain = useMemo(
    () => domains.find((domain) => domain.id === selectedIndustry) ?? domains[0],
    [domains, selectedIndustry],
  );
  const allTechnologies = useMemo(() => registeredTechnologies({ domains }), [domains]);
  const technologyChoices = useMemo(() => mode === "can"
    ? allTechnologies.filter(technology => isCanTechnology(technology.id, technology.family))
    : allTechnologies, [allTechnologies, mode]);
  const [technologySearch, setTechnologySearch] = useState('');
  const technologySearchResult = useMemo(() => searchTechnologies(technologyChoices, technologySearch), [technologyChoices, technologySearch]);

  useEffect(() => {
    let active = true;
    setCatalogLoaded(false); setCatalogError('');
    getCatalog({ strict: true })
      .then((catalog) => {
        if (!active) return;
        if (!catalog.domains.length) throw new Error('Der vollständige Technologiekatalog enthält keine Profile.');
        const nextDomains = catalog.domains;
        setDomains(nextDomains);
        setCatalogLoaded(true);
        setSelectedIndustry((current) => nextDomains.some((domain) => domain.id === current)
          ? current : nextDomains.find((domain) => domain.id === 'custom')?.id ?? nextDomains[0]?.id ?? 'custom');
      })
      .catch(error => {
        if (active) { setDomains([]); setCatalogError(error instanceof Error ? error.message : 'Technologiekatalog konnte nicht geladen werden.'); }
      });
    return () => {
      active = false;
    };
  }, [catalogReload]);

  useEffect(() => {
    let active = true;
    setWizardPreferencesReady(false);
    setWizardRestoreError('');
    void getWorkflowSummary(projectId).then(async (nextWorkflow) => {
      if (!active) return;
      setLinkedDraftId(new URL(window.location.href).searchParams.get('draft') ?? '');
      setWorkflow(nextWorkflow);
      const fallbackModelType = typeof nextWorkflow.parameters?.industry === "string"
        ? nextWorkflow.parameters.industry
        : undefined;
      const preferences = normalizeEngineeringWizardSettings(
        nextWorkflow.context.engineering_wizard_settings,
        fallbackModelType,
      );
      setProjectName(preferences.project_name);
      projectNameBaselineRef.current = preferences.project_name;
      setSelectedIndustry(preferences.model_type);
      setScope(preferences.scope_ids);
      setProcess(preferences.process_ids);
      const legacyContext = takeLegacyWizardContext(projectId);
      const restored = restoredWizardContext(nextWorkflow.context.agent_wizard_status, projectId)
        ?? legacyContext;
      const intake = parseProjectIntake(window.sessionStorage.getItem(projectIntakeKey(projectId)), projectId);
      const selectedRecovery = localRecoverySelectionRef.current;
      const serverStored = await intakeStore.read();
      const stored = selectedRecovery ?? serverStored;
      setLocalRecoveryAvailable(Boolean(intakeStore.recovery) && !selectedRecovery);
      localRecoverySelectionRef.current = null;
      if (!active) return;
      if (!restored || intakeStore.editableFor(wizardRequestRevision(nextWorkflow.context, restored.run_id))) {
        if (stored && (!intake || intake === stored.taskText)) {
          const restoredSource = documentRequestSource(stored.taskText,
            stored.taskFiles.filter(file => file.source !== 'reference').map(formatTaskAttachment));
          restoredDocumentSourceBaselineRef.current = { projectId, mode, source: restoredSource };
          restoredDocumentSourceEditIntentRef.current = null;
          restoredIntakeFailures.current = { source: restoredSource, documentError: stored.documentIntakeError ?? '',
            referenceSignature: stored.referenceSignature ?? '', referenceError: stored.referenceError ?? '', project: projectId, mode };
          if (stored.documentIntakeError) documentAttemptRef.current = JSON.stringify([projectId, restoredSource]);
          if (stored.referenceError && stored.referenceSignature) sourcePlanAttemptRef.current = { signature: stored.referenceSignature, project: projectId, mode };
          setTaskText(stored.taskText);
          if (typeof stored.projectName === 'string' && (stored.projectName === preferences.project_name
              || stored.projectNameBaseline === preferences.project_name)) setProjectName(stored.projectName);
          if (stored.linkedDraftId) setLinkedDraftId(stored.linkedDraftId);
          setIntakeRequirement(intake);
          setNotes(stored.notes);
          setTaskFiles(stored.taskFiles);
          setSelectedIndustry(stored.selectedIndustry);
          setSelectedTechnologies(stored.selectedTechnologies);
          setNetworkArchitecture(stored.networkArchitecture);
          manualTechnologyScopeRef.current = stored.manualTechnologyScope;
          manualNetworkArchitectureRef.current = stored.manualNetworkArchitecture;
          setAcceptedDomainMismatch(stored.acceptedDomainMismatch);
          setEquipmentEdits(stored.equipmentEdits);
          setCommunicationSystemEdits(stored.communicationSystemEdits);
          setEquipmentClusterEdits(stored.equipmentClusterEdits);
          setDocumentIntake(stored.documentIntake);
          setReviewedDocument(stored.reviewedDocument ? { ...stored.reviewedDocument, mode: stored.reviewedDocument.mode ?? mode } : null);
          setDocumentAnswers(stored.documentAnswers);
          setDocumentTechnologyAnswers(stored.documentTechnologyAnswers ?? { source: '', project: '', mode, values: {} });
          setDocumentFunctions(stored.documentFunctions);
          setDocumentRoles(stored.documentRoles);
          setDocumentMinimum(stored.documentMinimum);
          setReferenceExample(stored.referenceExample);
          setReferenceClarification(stored.referenceClarification);
          setReferenceDesign(restoreReferenceDesignMode(stored.referenceDesign ?? null, mode));
          setReferenceOriginDraft(restoreValueOriginDraft(stored.referenceOriginDraft));
          if (stored.scope) setScope(stored.scope);
          if (stored.process) setProcess(stored.process);
          setResumePassive(true);
          setArchitectureAiProposal(stored.architectureAiProposal ?? '');
          setParameterMode(stored.parameterMode ?? 'defaults');
          if (stored.customParameters) setCustomParameters(stored.customParameters);
          setStep(Math.max(0, Math.min(stored.step, wizardQuestionnaireSteps(mode).length)));
        } else if (intake) {
          setTaskText(intake);
          setIntakeRequirement(intake);
          // The new requirement must not inherit automotive defaults from another task.
          const evidence = engineeringDomainEvidence(intake);
          setSelectedIndustry(evidence.domain === 'generic'
            ? /\b(?:raspberry|rasberry|rasperry|respary)[\s-]*pi\b|\braspi\b/i.test(intake) ? 'embedded_systems' : 'custom'
            : evidence.domain);
        }
        return;
      }
      if (intake) setStatusError('Ein gespeicherter Auftrag ist bereits vorhanden. Deine neue Projektanforderung bleibt als Entwurf erhalten; der laufende Auftrag wurde nicht ersetzt.');
      setSubmittedContext(restored);
      setResumePassive(true);
      setRunId(restored.run_id);
      wizardRunRef.current = restored.run_id;
      requestRevisionRef.current = wizardRequestRevision(nextWorkflow.context, restored.run_id);
      setScope(restored.scope_ids);
      setProcess(restored.process_ids.length ? restored.process_ids : preferences.process_ids);
      setProjectName(restored.project_name || preferences.project_name);
      setSelectedIndustry(restored.model_type || preferences.model_type);
      const restoredSource = documentRequestSource(restored.task, []);
      restoredDocumentSourceBaselineRef.current = { projectId, mode: restored.mode, source: restoredSource };
      restoredDocumentSourceEditIntentRef.current = null;
      setTaskText(restored.task);
      setSubmittedAt(0);
      setPhase("status");
      setStep(wizardQuestionnaireSteps(restored.mode).length);
      void writeWizardDiagnostic("workflow", {
        projectId,
        runId: restored.run_id,
        step: "status-overview",
        event: "popup-status-restored",
        details: "Die Statusübersicht wurde aus dem gespeicherten Projektkontext wiederhergestellt.",
      }).catch(() => undefined);
    }).catch(error => {
      if (active) setWizardRestoreError(error instanceof Error ? error.message : 'Gespeicherter Auftrag konnte nicht geladen werden.');
    }).finally(() => {
      if (active) setWizardPreferencesReady(true);
    });
    return () => {
      active = false;
    };
  }, [projectId, mode, wizardRestoreRevision, intakeStore]);

  useEffect(() => {
    if (!wizardPreferencesReady || wizardRestoreError || phase !== 'questionnaire' || readActiveProjectId() !== projectId) return;
    const state: PersistedIntake = {
      taskText, notes, taskFiles, step, selectedIndustry, selectedTechnologies, networkArchitecture,
      manualTechnologyScope: manualTechnologyScopeRef.current,
      manualNetworkArchitecture: manualNetworkArchitectureRef.current,
      acceptedDomainMismatch, equipmentEdits, communicationSystemEdits, equipmentClusterEdits,
      documentIntake, reviewedDocument, documentAnswers, documentTechnologyAnswers, documentFunctions, documentRoles, documentMinimum,
      referenceExample, referenceClarification,
      architectureAiProposal, parameterMode, customParameters,
      documentIntakeError, referenceError, referenceSignature,
      referenceDesign, referenceOriginDraft, scope, process,
      projectName, projectNameBaseline: projectNameBaselineRef.current, linkedDraftId,
    };
    intakeSnapshotRef.current = state;
    setDraftSaveState('saving');
    intakeTimerRef.current = window.setTimeout(() => { intakeTimerRef.current = null; void persistIntake(state).catch(() => undefined); }, 250);
    return () => { if (intakeTimerRef.current !== null) window.clearTimeout(intakeTimerRef.current); intakeTimerRef.current = null; };
  }, [projectId, mode, phase, wizardPreferencesReady, wizardRestoreError, taskText, notes, taskFiles, step,
    selectedIndustry, selectedTechnologies, networkArchitecture, acceptedDomainMismatch, equipmentEdits,
    communicationSystemEdits, equipmentClusterEdits, documentIntake, reviewedDocument, documentAnswers,
    documentTechnologyAnswers, documentFunctions, documentRoles, documentMinimum, referenceExample, referenceClarification,
    architectureAiProposal, parameterMode, customParameters, documentIntakeError, referenceError, referenceSignature,
    referenceDesign, referenceOriginDraft, scope, process, intakeStore, projectName, linkedDraftId]);

  async function persistIntake(state: PersistedIntake) {
    setDraftSaveState('saving');
    try {
      await intakeStore.save(state);
      if (readActiveProjectId() === projectId && intakeSnapshotRef.current === state) {
        setDraftStorageError(''); setDraftSaveState('saved');
      }
    } catch (error) {
      if (readActiveProjectId() === projectId) {
        setDraftStorageError(error instanceof Error ? error.message : 'Die Entwurfsspeicherung ist nicht verfügbar.');
        setDraftSaveState('error');
      }
      throw error;
    }
  }

  async function flushIntake() {
    if (pendingTaskFiles.length) {
      const message = 'Ausgewählte Dateien zuerst einlesen oder die Auswahl ausdrücklich verwerfen.';
      setTaskAttachmentError(message);
      throw new Error(message);
    }
    if (phase !== 'questionnaire' || !intakeSnapshotRef.current) return;
    if (intakeTimerRef.current !== null) window.clearTimeout(intakeTimerRef.current);
    intakeTimerRef.current = null;
    if (projectNameDirtyRef.current && projectName.trim())
      await persistProjectName(projectName, projectNameEditRevisionRef.current);
    await persistIntake(intakeSnapshotRef.current);
  }

  useEffect(() => {
    registerCloseGuard?.(flushIntake);
    return () => registerCloseGuard?.(null);
  });
  useEffect(() => {
    const preventUnsavedClose = (event: BeforeUnloadEvent) => {
      if (phase === 'questionnaire' && (pendingTaskFiles.length > 0 || ['saving', 'error'].includes(draftSaveState))) {
        event.preventDefault(); event.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', preventUnsavedClose);
    return () => window.removeEventListener('beforeunload', preventUnsavedClose);
  }, [phase, draftSaveState, pendingTaskFiles.length]);

  useEffect(() => {
    if (!wizardPreferencesReady || wizardRestoreError || phase !== 'questionnaire') return;
    if (taskText.trim()) {
      window.sessionStorage.setItem(projectIntakeKey(projectId), JSON.stringify({ projectId, requirement: taskText }));
    } else {
      window.sessionStorage.removeItem(projectIntakeKey(projectId));
    }
  }, [phase, projectId, taskText, wizardPreferencesReady, wizardRestoreError]);

  useEffect(() => {
    if (!wizardPreferencesReady || wizardRestoreError || phase !== 'questionnaire' || manualTechnologyScopeRef.current === `${mode}:${selectedDomain?.id}`) return;
    const requested = technologyChoices.filter(technology => !["PLANNED", "NOT_SUPPORTED"].includes(technology.implementation_status ?? "IMPLEMENTED") && recognizedEquipment.communicationSystems
      .some(system => technologyMatchesRecognizedSystem(technology, system))).map(technology => technology.id);
    if (requested.length) {
      setSelectedTechnologies(requested);
      return;
    }
    if (mode === "can") {
      const canIds = technologyChoices.map((technology) => technology.id);
      const preferred = ["can_fd", "can", "can_xl"].filter((id) => canIds.includes(id));
      setSelectedTechnologies(preferred.length ? preferred : canIds.slice(0, 3));
      return;
    }
    setSelectedTechnologies(defaultWizardTechnologyIds(selectedDomain));
  }, [mode, phase, recognizedEquipment.communicationSystems, selectedDomain, technologyChoices, wizardPreferencesReady, wizardRestoreError]);

  useEffect(() => {
    if (phase !== "status" || !runId) return;
    let active = true;
    let refreshing = false;
    let routingSignature = "";
    const refreshStatus = async () => {
      if (refreshing) return;
      refreshing = true;
      const epoch = workflowEpochRef.current;
      try {
        const [nextWorkflow, conversation] = await Promise.all([getWorkflowSummary(projectId), readConversation(projectId)]);
        if (!active || epoch !== workflowEpochRef.current) return;
        setWorkflow(nextWorkflow);
        requestRevisionRef.current = wizardRequestRevision(nextWorkflow.context, runId) ?? requestRevisionRef.current;
        setWizardConversation(conversation.data);
        const nextSignature = JSON.stringify({
          versions: nextWorkflow.versions,
          routing: nextWorkflow.artifact_checks?.routing,
        });
        if (nextSignature !== routingSignature) {
          const nextRoutes = await listRoutes(projectId);
          if (!active || epoch !== workflowEpochRef.current) return;
          setRoutingEntries(nextRoutes);
          routingSignature = nextSignature;
        }
        setStatusRefreshError("");
        statusRefreshErrorRef.current = "";
      } catch (error) {
        if (!active) return;
        const message = error instanceof Error ? error.message : "Status konnte nicht geladen werden.";
        setStatusRefreshError(message);
        if (statusRefreshErrorRef.current !== message) {
          statusRefreshErrorRef.current = message;
          void writeWizardDiagnostic("error", {
            projectId,
            runId,
            step: "status-overview",
            event: "status-refresh-failed",
            details: message,
          }).catch(() => undefined);
        }
      } finally {
        refreshing = false;
      }
    };
    const handleWorkflowChanged = () => void refreshStatus();
    void refreshStatus();
    const interval = window.setInterval(refreshStatus, 5000);
    window.addEventListener(WORKFLOW_CHANGED_EVENT, handleWorkflowChanged);
    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener(WORKFLOW_CHANGED_EVENT, handleWorkflowChanged);
    };
  }, [phase, projectId, runId]);

  useEffect(() => {
    if (phase !== 'status' || readActiveProjectId() !== projectId) return;
    const current = wizardContextForRequest(workflow, projectId, runId, requestRevisionRef.current);
    const next = restoredWizardContext(current, projectId);
    if (!next) return;
    // Only the submitted status view follows the accepted request. Draft task,
    // questionnaire choices and an unsent supplement stay under user control.
    const request = workflow?.context.wizard_request as Record<string, unknown> | undefined;
    if (request?.parent_revision && next.hardware_counts && next.system_cluster_assignments) {
      next.planned_network_connections = plannedNetworkConnectionCount({
        architectureId: next.network_architecture?.id,
        participantLimits: normalizeEngineeringWizardSettings(workflow?.context.engineering_wizard_settings).bus_participant_limits,
        clusterAssignments: next.system_cluster_assignments,
        equipmentCounts: next.hardware_counts,
      });
    }
    setSubmittedContext(previous => JSON.stringify(previous) === JSON.stringify(next) ? previous : next);
  }, [phase, projectId, runId, workflow]);

  useEffect(() => {
    if (phase !== "status" || !runId || !wizardAgentError) return;
    const persistedExecution = readAgentRunStatus(workflow?.context?.agent_execution, runId);
    if (agentRunHasDurableOutcome(persistedExecution)) {
      setStatusError("");
      return;
    }
    if (agentRunIsActive(persistedExecution)) {
      void writeWizardDiagnostic("workflow", {
        projectId,
        runId,
        step: persistedExecution?.step ?? "popup-agent",
        event: "popup-stream-disconnected-background-continues",
        details: wizardAgentError.message || "Der Browserstream wurde getrennt; der Serverlauf arbeitet weiter.",
      }).catch(() => undefined);
      return;
    }
    const rawMessage = wizardAgentError.message || "Der Popup-Agent konnte nicht antworten.";
    const signature = `${runId}:${rawMessage}`;
    if (wizardErrorRef.current === signature) return;
    wizardErrorRef.current = signature;
    const message = agentErrorText(rawMessage);
    setStatusError(message);
    void writeWizardDiagnostic("error", {
      projectId,
      runId,
      step: "popup-agent",
      event: "popup-agent-failed",
      details: rawMessage,
    }).catch(() => undefined);
  }, [phase, projectId, runId, wizardAgentError, workflow]);

  useEffect(() => {
    if (phase !== "status" || !runId) return;
    let active = true;
    const refreshPerformance = async () => {
      try {
        const sample = await readWizardPerformance(projectId, runId, "status-overview");
        if (active) setPerformance(sample);
      } catch (error) {
        if (!active) return;
        const message = error instanceof Error ? error.message : "Auslastung konnte nicht gelesen werden.";
        setStatusError((current) => current || message);
      }
    };
    void refreshPerformance();
    const interval = window.setInterval(refreshPerformance, 10000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [phase, projectId, runId]);

  const currentQuestion = useMemo(
    () => wizardQuestionFromConversation(wizardConversation, runId),
    [runId, wizardConversation],
  );
  const currentRunMessages = useMemo(() => {
    if (!runId) return [];
    const requestIndex = wizardMessages.findLastIndex((message) => (
      message.role === "user" && textFromParts(message.parts).includes(`- Lauf-ID: ${runId}`)
    ));
    return requestIndex >= 0 ? wizardMessages.slice(requestIndex) : [];
  }, [runId, wizardMessages]);
  const execution = resolveAgentRunStep(readAgentRunStatus(workflow?.context?.agent_execution, runId), workflow?.statuses ?? {});
  const rawWizardStatus = workflow?.context?.agent_wizard_status;
  const automaticResumeCount = rawWizardStatus && typeof rawWizardStatus === "object"
    ? Math.max(0, Number((rawWizardStatus as Record<string, unknown>).automatic_resume_count) || 0)
    : submittedContext?.automatic_resume_count ?? 0;
  const transportPending = wizardAgentStatus === "submitted" || wizardAgentStatus === "streaming";
  const agentPending = transportPending || reviewActionBusy || agentRunIsActive(execution);
  const executionStopped = !agentPending && (execution?.state === "BLOCKED" || execution?.state === "RUNNING");
  const displayedStatusError = statusError || statusRefreshError;
  const canReturnToQuestionnaire = wizardCanReturnToQuestionnaire({
    phase,
    busy: submitting || !wizardPreferencesReady || agentPending,
    executionState: execution?.state,
    hasVisibleError: Boolean(displayedStatusError),
    hasBlockingFindings: Boolean(execution?.blocking_findings?.length),
  });
  const parameterTool = currentRunMessages.flatMap((message) => message.parts).findLast((part) => (
    part.type === "tool-configure_workflow_parameters"
    || (part.type === "dynamic-tool" && part.toolName === "configure_workflow_parameters")
  ));
  const parameterToolState = parameterTool && "state" in parameterTool ? parameterTool.state : undefined;
  const parametersConfigured = Object.keys(workflow?.parameters ?? {}).length > 0;
  const parameterStatus = workflow?.steps.find((item) => item.id === "parameters")?.status ?? "EMPTY";
  const parametersWorking = parametersAreWorking(
    agentPending,
    readAgentRunStatus(workflow?.context?.agent_execution, runId),
    parameterToolState,
  );
  const parameterProgress = useSymbolicParameterProgress(runId, parameterProgressTarget(
    parametersConfigured,
    parametersWorking ? "input-available" : undefined,
    wizardStepProgress(parameterStatus),
  ), phase === "status" && parametersWorking);

  useEffect(() => {
    if (phase !== "status" || !workflow || !runId) return;
    const signature = workflow.steps
      .map((item) => `${item.id}:${item.status}:${item.version}`)
      .join("|");
    if (workflowSignatureRef.current === signature) return;
    workflowSignatureRef.current = signature;
    void writeWizardDiagnostic("workflow", {
      projectId,
      runId,
      step: workflow.steps.find((item) => WORKFLOW_PROGRESS_BY_STATUS[item.status] < 100)?.id ?? "complete",
      event: "workflow-status-changed",
      details: Object.fromEntries(workflow.steps.map((item) => [item.id, {
        status: item.status,
        version: item.version,
        progress: wizardStepProgress(item.status),
      }])),
    }).catch(() => undefined);
  }, [phase, projectId, runId, workflow]);

  useEffect(() => {
    if (phase !== "status" || !currentQuestion || currentQuestion.id === answeredQuestionKey || !runId) return;
    if (loggedQuestionRef.current === currentQuestion.id) return;
    loggedQuestionRef.current = currentQuestion.id;
    void writeWizardDiagnostic("question", {
      projectId,
      runId,
      step: workflow?.steps.find((item) => WORKFLOW_PROGRESS_BY_STATUS[item.status] < 100)?.id ?? "agent",
      event: "question-detected",
      details: { question_id: currentQuestion.id, question: currentQuestion.question },
    }).catch(() => undefined);
  }, [answeredQuestionKey, currentQuestion, phase, projectId, runId, workflow]);

  const persistProjectName = useCallback(async (name: string, editRevision: number) => {
    if (projectNameSaveTimerRef.current !== null) {
      window.clearTimeout(projectNameSaveTimerRef.current);
      projectNameSaveTimerRef.current = null;
    }
    const normalizedName = name.trim().slice(0, 120);
    const write = projectNameWriteQueueRef.current.catch(() => undefined).then(async () => {
      if (readActiveProjectId() !== projectId) throw new Error("Das Projekt wurde gewechselt. Der Projektname wurde nicht in ein anderes Projekt geschrieben.");
      const latestWorkflow = await getWorkflowSummary(projectId, { fresh: true });
      const settings = normalizeEngineeringWizardSettings(latestWorkflow.context.engineering_wizard_settings);
      await setWorkflowContext({
        engineering_wizard_settings: { ...settings, project_name: normalizedName },
      }, projectId);
    });
    projectNameWriteQueueRef.current = write.then(() => undefined, () => undefined);
    try {
      await write;
      if (projectNameEditRevisionRef.current === editRevision) {
        projectNameDirtyRef.current = false;
        setProjectNameSaveStatus("saved");
        setProjectNameSaveError("");
      }
    } catch (error) {
      if (projectNameEditRevisionRef.current === editRevision) {
        setProjectNameSaveStatus("error");
        setProjectNameSaveError(error instanceof Error ? error.message : "Projektname konnte nicht gespeichert werden.");
      }
      throw error;
    }
  }, [projectId]);

  useEffect(() => {
    if (phase !== "questionnaire" || !wizardPreferencesReady || !projectNameDirtyRef.current) return;
    const editRevision = projectNameEditRevisionRef.current;
    projectNameSaveTimerRef.current = window.setTimeout(() => {
      projectNameSaveTimerRef.current = null;
      void persistProjectName(projectName, editRevision).catch(() => undefined);
    }, 300);
    return () => {
      if (projectNameSaveTimerRef.current !== null) {
        window.clearTimeout(projectNameSaveTimerRef.current);
        projectNameSaveTimerRef.current = null;
      }
    };
  }, [phase, projectName, wizardPreferencesReady, persistProjectName]);

  function changeProjectName(value: string) {
    projectNameEditRevisionRef.current += 1;
    projectNameDirtyRef.current = true;
    setProjectName(value);
    setProjectNameSaveStatus("saving");
    setProjectNameSaveError("");
  }

  async function navigateQuestionnaireStep(index: number) {
    if (pendingTaskFiles.length && index !== step) {
      setTaskAttachmentError('Ausgewählte Dateien zuerst einlesen oder die Auswahl ausdrücklich verwerfen.');
      return;
    }
    if (phase === "status" && (!canReturnToQuestionnaire || index >= questionnaireSteps.length)) return;
    const navigationIntent = ++stepNavigationIntentRef.current;
    const navigationProjectId = projectId;
    const navigationMode = mode;
    if (phase === "status") {
      intakeStore.bindRequest(requestRevisionRef.current);
      setPhase("questionnaire");
    }
    if (index > step && questionnaireSteps[step]?.id === "project" && projectReady) {
      try {
        await persistProjectName(projectName, projectNameEditRevisionRef.current);
      } catch {
        return;
      }
    }
    if (navigationIntent !== stepNavigationIntentRef.current
      || stepNavigationContextRef.current.projectId !== navigationProjectId
      || stepNavigationContextRef.current.mode !== navigationMode
      || readActiveProjectId() !== navigationProjectId) return;
    if (phase === 'questionnaire' && intakeSnapshotRef.current) {
      const next = { ...intakeSnapshotRef.current, step: index };
      try { await persistIntake(next); } catch { return; }
      if (navigationIntent !== stepNavigationIntentRef.current || readActiveProjectId() !== navigationProjectId) return;
    }
    setStep(index);
  }

  useEffect(() => {
    if (phase !== "status" || !submittedAt || currentRunMessages.length || missingResponseLogRef.current || !runId) return;
    const remaining = Math.max(0, 15000 - (Date.now() - submittedAt));
    const timer = window.setTimeout(() => {
      missingResponseLogRef.current = true;
      void writeWizardDiagnostic("question", {
        projectId,
        runId,
        step: "agent-start",
        event: "agent-response-missing",
        details: "15 Sekunden nach der Übernahme war noch keine Agentennachricht im Projektverlauf sichtbar.",
      }).catch(() => undefined);
    }, remaining);
    return () => window.clearTimeout(timer);
  }, [currentRunMessages.length, phase, projectId, runId, submittedAt]);

  useEffect(() => {
    if (phase !== "status" || !workflow || !runId || currentQuestion) return;
    const blocking = workflow.steps.find((item) => item.status === "ERROR");
    if (!blocking) return;
    const signature = `${blocking.id}:${blocking.version}`;
    if (missingQuestionSignatureRef.current === signature) return;
    const timer = window.setTimeout(() => {
      missingQuestionSignatureRef.current = signature;
      void writeWizardDiagnostic("question", {
        projectId,
        runId,
        step: blocking.id,
        event: "required-question-missing",
        details: `Workflow-Schritt ${blocking.label} steht auf ERROR, aber es wurde keine reduzierte Agentenrückfrage erkannt.`,
      }).catch(() => undefined);
    }, 8000);
    return () => window.clearTimeout(timer);
  }, [currentQuestion, phase, projectId, runId, workflow]);

  const technologyGroup: ChoiceGroup = useMemo(() => ({
    id: "technologies",
    label: "Netzwerktechnologien",
    multi: true,
    options: technologyChoices.map((technology) => {
      const label = technology.label ?? technologyLabel(technology.id, technology.family);
      return {
        id: technology.id,
        label,
        detail: `${technology.implementation_status ?? "IMPLEMENTED"} · ${technology.connection_type === "DIRECT_IO" ? "Direktleitung" : technology.layer ?? technology.medium} · ${technology.hardware_interface ?? technology.topology}${technology.max_payload_bytes && technology.connection_type !== "DIRECT_IO" ? ` · max. ${technology.max_payload_bytes} B` : ""} · Kapazität: ${technology.capacity_evidence?.status === "NOT_APPLICABLE" ? "nicht anwendbar; Timing prüfen" : technology.capacity_evidence?.status === "MODEL_AVAILABLE" ? "Modell vorhanden, Gerätedaten prüfen" : technology.capacity_evidence?.status === "MODEL_MISSING" ? "kein Nachweismodell" : "Nachweisstatus offen"}${technology.parameter_proposals?.options?.length ? ` · Referenzbereiche zur Prüfung: ${technology.parameter_proposals.options.map((option) => `${option.mode} ≤ ${option.maximum} ${technology.parameter_proposals?.unit ?? ""}`).join(", ")}` : technology.parameter_proposals?.candidate ? ` · Katalogvorschlag ${technology.parameter_proposals.candidate} ${technology.parameter_proposals.unit ?? ""} (unbestätigt)` : ""}`,
        value: `${label} (${technology.id})`,
      };
    }),
  }), [technologyChoices]);
  const technologyOptionsById = new Map(technologyGroup.options.map(option => [option.id, option]));
  const visibleTechnologyOptions = technologySearchResult.technologies.flatMap(technology => {
    const option = technologyOptionsById.get(technology.id);
    return option ? [option] : [];
  });
  const unavailableTechnologyIds = new Set(technologyChoices.filter(technology =>
    ['PLANNED', 'NOT_SUPPORTED'].includes(technology.implementation_status ?? 'IMPLEMENTED')).map(technology => technology.id));
  const selectedDeviceConnectionTypes = useMemo(() => [...new Set(allTechnologies
    .filter((technology) => selectedTechnologies.includes(technology.id))
    .map((technology) => canonicalCommunicationSystem(`${technology.id} ${technology.family} ${technology.label ?? ""}`))
    .filter(Boolean))], [allTechnologies, selectedTechnologies]);
  const communicationSystemSource = [
    equipmentReviewSource,
    selectedIndustry,
  ].join("\n");
  const unboundCommunicationBasis = communicationSystemEdits.source !== communicationSystemSource && Object.keys(communicationSystemEdits.values).length > 0;
  const communicationSystemRows = useMemo(() => communicationSystemInputRows({
    edits: communicationSystemEdits.source === communicationSystemSource || extendingController ? communicationSystemEdits.values : {},
    recognizedSystemCounts: recognizedEquipment.communicationSystemCounts,
    recognizedSystems: recognizedEquipment.communicationSystems,
    selectedTechnologyIds: selectedTechnologies,
    technologies: technologyChoices,
  }), [communicationSystemEdits, communicationSystemSource, recognizedEquipment.communicationSystemCounts, recognizedEquipment.communicationSystems, selectedTechnologies, technologyChoices]);
  const basisCommunicationRows = useMemo(() => communicationSystemInputRows({
    edits: communicationSystemEdits.values,
    recognizedSystemCounts: recognizedEquipment.communicationSystemCounts,
    recognizedSystems: recognizedEquipment.communicationSystems,
    selectedTechnologyIds: selectedTechnologies,
    technologies: technologyChoices,
  }), [communicationSystemEdits.values, recognizedEquipment.communicationSystemCounts, recognizedEquipment.communicationSystems, selectedTechnologies, technologyChoices]);
  const communicationSystemReady = !unboundCommunicationBasis && !basisCommunicationRows.some(row => row.conflict)
    && communicationSystemRows.every(row => !row.conflict && !row.unresolved && /^\d+$/.test(row.value) && Number(row.value) <= 1000);
  const communicationSystemCounts = (communicationSystemReady ? communicationSystemRows.filter(row => !row.unresolved) : []).map((row) => ({
    id: row.id,
    label: row.label,
    recognized: row.recognized,
    count: Number(row.value),
  }));
  function confirmBasisCountsForSource(scope: 'all' | 'devices' | 'communication' = 'all') {
    const present = (values: Record<string, string>) => Object.fromEntries(Object.entries(values).filter(([, value]) => value !== ''));
    const deviceValues = present(equipmentEdits.values);
    const networkIds = new Set(communicationSystemRows.map(row => row.id));
    if (scope !== 'devices' && basisCommunicationRows.some(row => row.conflict || (row.unresolved && row.explicit && row.value !== ''))) {
      setDocumentIntakeError('Widersprüchliche oder nicht zugeordnete Kommunikationsmengen bitte in der betreffenden Zeile klären.');
      return false;
    }
    const networkValues = present({ ...communicationSystemEdits.values, ...Object.fromEntries(basisCommunicationRows.filter(row => networkIds.has(row.id) && row.explicit).map(row => [row.id, row.value])) });
    if (![...(scope === 'communication' ? [] : Object.values(deviceValues)), ...(scope === 'devices' ? [] : Object.values(networkValues))].every(value => /^\d+$/.test(value) && Number(value) <= 1000)) {
      setDocumentIntakeError('Basisangaben müssen ganze Anzahlen zwischen 0 und 1000 sein. Leere Felder bleiben offen.');
      return false;
    }
    if (scope !== 'communication') setEquipmentEdits({ source: equipmentReviewSource, values: deviceValues });
    if (scope !== 'devices') setCommunicationSystemEdits({ source: communicationSystemSource, values: networkValues });
    return true;
  }

  function renderEquipmentCountInputs(basis = false) {
    return <>
      {!basis && unboundEquipmentBasis && <p role="status">Vorhandene Basisangaben sind noch nicht an diese Quelle gebunden. Bitte in Schritt 1 die Quelle übernehmen.</p>}
      <div className="agent-basis-grid" aria-label="Gerätezahlen">
        {EQUIPMENT_CATEGORIES.map(({ key, label }) => <section key={key} className="agent-basis-card">
          <h4>{label}</h4>
          {!basis && <dl><div><dt>Erkannt</dt><dd>{identifiedCounts[key]}</dd></div>
            {recognizedEquipment.targetCounts[key] !== identifiedCounts[key] && <div><dt>Laut Text</dt><dd>{recognizedEquipment.targetCounts[key]}</dd></div>}
          </dl>}
          <label><span>{basis ? 'Anzahl' : 'Verbindliche Anzahl'}</span>
                      <input aria-label={`${label}: ${basis ? "Basisanzahl" : "verbindliche Anzahl"}`} type="number" min="0" max="1000" step="1"
                        value={basis || unboundEquipmentBasis ? (equipmentEdits.values[key] ?? (basis && currentDocumentProposal?.quantity_analysis?.roles[key]?.state === "KNOWN" ? String(currentDocumentProposal.quantity_analysis.roles[key].quantity) : basis && Number(equipmentValues[key]) > 0 ? equipmentValues[key] : "")) : equipmentValues[key]} disabled={effectiveBusy}
                        readOnly={!basis && unboundEquipmentBasis}
                        onChange={(event) => setEquipmentEdits({
                          source: Object.keys(equipmentEdits.values).length > 0 && equipmentEdits.source !== equipmentReviewSource
                            ? equipmentEdits.source : equipmentReviewSource,
                          values: { ...(basis || unboundEquipmentBasis ? equipmentEdits.values : equipmentValues), [key]: event.target.value },
                        })} />

          </label>
        </section>)}
      </div>
      {!basis && renderCommunicationCountInputs()}
    </>;
  }

  function renderCommunicationCountInputs(basis = false) {
    return <>
          <table className="agent-equipment-table" aria-label={basis ? "Kommunikationssysteme festlegen" : "Kommunikationssysteme prüfen"}>
            <thead><tr><th>Kommunikationssystem</th><th>Anzahl</th></tr></thead>
            <tbody>{(basis || unboundCommunicationBasis ? basisCommunicationRows : communicationSystemRows).map((row) => (
              <tr key={row.id} data-communication-system-id={row.id}>
                <th scope="row">
                  {row.label}
                  <small>{row.detail}</small>
                  {row.conflict && <small role="alert">Widersprüchliche Werte: {row.conflictValues.join(" / ")}. Bitte Anzahl neu eingeben.</small>}
                  {row.unresolved && <small role="alert">Kommunikation ist keiner eindeutig ausgewählten Technologie zugeordnet. Bitte zuordnen oder die Vorgabe leeren.</small>}
                </th>
                <td>
                  <div className="agent-count-stack">
                    {!basis && <span><small>Erkannt</small><b>{row.recognized}</b></span>}
                    <label>
                      <small>{basis ? "Anzahl" : "Verbindlich"}</small>
                      <input aria-label={`${row.label}: ${basis ? "Basisanzahl" : "verbindliche Anzahl"}`} type="number" min="0" max="1000" step="1"
                        value={row.conflict ? "" : basis || unboundCommunicationBasis ? (row.explicit ? row.value : (basis && row.recognized > 0 ? String(row.recognized) : "")) : row.value} disabled={effectiveBusy}
                        readOnly={!basis && unboundCommunicationBasis}
                        onChange={(event) => {
                          const values = { ...communicationSystemEdits.values };
                          for (const key of row.legacyKeys) delete values[key];
                          values[row.id] = event.target.value;
                          // Editing a single field must not rebind stale unrelated values.
                          const hasUnboundValues = Object.keys(communicationSystemEdits.values).length > 0
                            && communicationSystemEdits.source !== communicationSystemSource;
                          setCommunicationSystemEdits({ source: hasUnboundValues ? communicationSystemEdits.source : communicationSystemSource, values });
                        }} />
                    </label>
                  </div>
                </td>
              </tr>
            ))}</tbody>
          </table>
    </>;
  }

  const equipmentClusterSource = [
    equipmentReviewSource,
    selectedIndustry,
    plannedEquipment.chains.map((chain) => `${chain.device_type}:${chain.hardware_name}`).join("|"),
  ].join("\n");
  useEffect(() => {
    const controller = new AbortController();
    const endpoints = plannedEquipment.chains
      .filter((chain) => chain.device_type === "SensorController" || chain.device_type === "ActuatorController")
      .map((chain) => ({ name: chain.hardware_name, device_type: chain.device_type, interface_type: chain.interface_type }));
    const candidateControllers = plannedEquipment.chains
      .filter((chain) => isEngineeringControllerDevice(chain.device_type))
      .map((chain) => chain.hardware_name);
    if (!endpoints.length || !candidateControllers.length) {
      setLearnedEquipmentAssignments([]);
      setAssignmentLearningCorpusSize(0);
      return () => controller.abort();
    }
    void retrieveEquipmentAssignmentLearning({
      domain: previewDomain,
      endpoints,
      candidate_controllers: candidateControllers,
    }, controller.signal, projectId).then((result) => {
      if (controller.signal.aborted) return;
      setLearnedEquipmentAssignments(result.suggestions);
      setAssignmentLearningCorpusSize(result.corpus_projects);
    }).catch((error) => {
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        setLearnedEquipmentAssignments([]);
      }
    });
    return () => controller.abort();
  }, [plannedEquipment.chains, previewDomain, projectId, assignmentLearningRevision]);
  const [functionalHistory, setFunctionalHistory] = useState<FunctionalPartnerSuggestion[]>([]);
  const [functionalExperience, setFunctionalExperience] = useState<Record<string, boolean>>({});
  // Array identities change while typing; only the semantic query scope should
  // dispatch server work. Aborting a fetch cannot cancel work already received.
  const functionalExperienceScope = JSON.stringify({ industry: previewDomain, bus_types: selectedTechnologies,
    candidate_controllers: plannedEquipment.chains.filter(chain => isEngineeringControllerDevice(chain.device_type)).map(chain => chain.hardware_name) });
  useEffect(() => {
    const controller = new AbortController();
    setFunctionalExperience({}); setFunctionalHistory([]);
    const timer = window.setTimeout(() => {
      void retrieveGenerationExperience(JSON.parse(functionalExperienceScope), controller.signal, projectId).then(result => {
        if (!controller.signal.aborted) { setFunctionalHistory(result.experience.functional_partner_suggestions ?? []); setFunctionalExperience(Object.fromEntries((result.experience.functional_partner_suggestions ?? []).map(choice =>
          [hmiSignalKey({ source: choice.source, target: choice.target, signals: [], path: [] }, choice.signal), choice.accepted > choice.rejected]))); }
      }).catch(() => undefined);
    }, 250);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [functionalExperienceScope, projectId]);
  const equipmentClusters = useMemo(() => buildEquipmentClusters(
    plannedEquipment.chains,
    communicationSystemCounts.map((item) => ({ id: item.id, label: item.label, count: item.count })),
    previewDomain,
    learnedEquipmentAssignments, functionalHistory, true,
  ), [communicationSystemCounts, learnedEquipmentAssignments, plannedEquipment.chains, previewDomain, functionalHistory]);
  const ecuOwnerOptions = useMemo(() => [...new Map(
    plannedEquipment.chains
      .filter((chain) => isEngineeringControllerDevice(chain.device_type))
      .map((chain) => [chain.hardware_name, chain]),
  ).values()].sort((left, right) => left.hardware_name.localeCompare(right.hardware_name, "de")), [plannedEquipment.chains]);
  const clusterEditValues = equipmentClusterEdits.source === equipmentClusterSource || extendingController ? equipmentClusterEdits.values : {};
  useEffect(() => {
    if (!extendingController) return;
    setCommunicationSystemEdits(current => ({ ...current, source: communicationSystemSource }));
    setEquipmentClusterEdits(current => ({ ...current, source: equipmentClusterSource }));
    controllerExtensionRef.current = null;
  }, [extendingController, communicationSystemSource, equipmentClusterSource]);
  const savedHmiSelections = useMemo(() => hmiSelectionsFromRoutes(
    submittedContext?.project_id === projectId
      ? (submittedContext.system_cluster_assignments ?? []).flatMap(cluster => cluster.hmi_routes ?? []) : [],
  ), [submittedContext, projectId]);
  const savedFunctionalSelections = useMemo(() => hmiSelectionsFromRoutes(
    submittedContext?.project_id === projectId ? (submittedContext.system_cluster_assignments ?? []).flatMap(cluster => cluster.functional_routes ?? []) : [],
  ), [submittedContext, projectId]);
  const equipmentClusterAssignments: EquipmentClusterAssignment[] = useMemo(() => {
    const assignments: EquipmentClusterAssignment[] = equipmentClusters.map((cluster, index) => {
    const edit = clusterEditValues[cluster.id];
    const selected = edit?.selected ?? true;
    const requestedNetworkId = edit?.networkId || cluster.recommendedNetworkId;
    const network = communicationSystemCounts.find((item) => item.id === requestedNetworkId)
      ?? (edit?.networkId ? { id: edit.networkId, label: `Nicht mehr ausgewählt (${edit.networkId})`, count: 0 } : undefined)
      ?? communicationSystemCounts.find((item) => item.id === cluster.recommendedNetworkId)
      ?? communicationSystemCounts[0]
      ?? { id: "", label: "Noch kein Netz", count: 0 };
    const busName = edit?.busName?.trim()
      || suggestedClusterBusName(cluster.label, index + 1, network.count > 1);
    const controllers = cluster.controllers.map((controller) => ({
      ...controller,
      sensors: [...controller.sensors],
      actuators: [...controller.actuators],
    }));
    const unassigned = cluster.unassigned.filter((leaf) => {
      const ownerName = edit?.owners?.[leaf.name] || edit?.owners?.["*"];
      if (!ownerName) return true;
      let owner = controllers.find((controller) => controller.name === ownerName);
      if (!owner) {
        const source = plannedEquipment.chains.find((chain) => isEngineeringControllerDevice(chain.device_type) && chain.hardware_name === ownerName);
        if (!source) return true;
        owner = { name: source.hardware_name, interfaceType: source.interface_type, sensors: [], actuators: [] };
        controllers.push(owner);
      }
      const assigned = { ...leaf, confidence: 1, reason: "Im Wizard bestätigte Controller-Zuordnung." };
      if (leaf.deviceType === "SensorController") owner.sensors.push(assigned);
      else owner.actuators.push(assigned);
      return false;
    });
    const reviewedCluster = { ...cluster, controllers, unassigned };
    const warnings = equipmentClusterBusWarnings(reviewedCluster, network.id, network.label);
    if (!communicationSystemCounts.some(item => item.id === network.id && item.count > 0)) {
      warnings.push('Das gewählte Kommunikationssystem ist nicht aktiv. Bitte eine aktive Bustechnik auswählen.');
    }
    return {
      cluster_id: cluster.id,
      bus_name: busName,
      counts: cluster.counts,
      devices: cluster.devices.length,
      evidence: cluster.evidence,
      label: cluster.label,
      network_id: network.id,
      network_label: network.label,
      selected,
      tree: controllers,
      unassigned,
      hmi_routes: selectHmiSignals(cluster.hmiRoutes, { ...hmiSelectionsForRequest(cluster.hmiRoutes, commandSource, plannedEquipment.chains), ...savedHmiSelections, ...edit?.hmiSignals }).map((route) => ({
        ...route,
        path: [route.source, network.label, "Gateway", route.target],
      })),
      functional_routes: selectHmiSignals(cluster.functionalRoutes, { ...functionalExperience, ...savedFunctionalSelections, ...edit?.functionalSignals }).map(route => {
        const history = functionalHistory.filter(choice => choice.source === route.source && choice.target === route.target && [...route.signals, ...(route.excluded_signals ?? [])].includes(choice.signal));
        return history.length ? { ...route, provenance: `${route.provenance}; reviewed_generation_experience`,
          reason: `${route.reason} Geprüfte frühere Auswahl: ${history.map(choice => `${choice.signal}: ${choice.accepted} bestätigt / ${choice.rejected} abgelehnt (${choice.proposal_refs.join(', ')})`).join('; ')}. Aktuelle Auswahl hat Vorrang.` } : route;
      }),
      validation: { valid: warnings.length === 0, warnings },
    };
    });
    // Apply explicit review corrections after the deterministic first pass. This
    // permits moving a leaf to a controller in another cluster and moving a whole
    // controller branch, while keeping the generated catalog itself immutable.
    for (const assignment of assignments) {
    const edit = clusterEditValues[assignment.cluster_id];
    for (const [leafName, ownerName] of Object.entries(edit?.owners ?? {})) {
      if (leafName === "*" || !ownerName) continue;
      let moved: NonNullable<EquipmentClusterAssignment["unassigned"]>[number] | undefined;
      for (const controller of assignment.tree ?? []) {
        const sensorIndex = controller.sensors.findIndex((leaf) => leaf.name === leafName);
        if (sensorIndex >= 0) moved = controller.sensors.splice(sensorIndex, 1)[0];
        const actuatorIndex = controller.actuators.findIndex((leaf) => leaf.name === leafName);
        if (actuatorIndex >= 0) moved = controller.actuators.splice(actuatorIndex, 1)[0];
      }
      const unresolvedIndex = assignment.unassigned?.findIndex((leaf) => leaf.name === leafName) ?? -1;
      if (!moved && unresolvedIndex >= 0) moved = assignment.unassigned?.splice(unresolvedIndex, 1)[0];
      if (!moved) continue;
      const targetAssignment = assignments.find((candidate) => candidate.tree?.some((controller) => controller.name === ownerName)) ?? assignment;
      let targetController = targetAssignment.tree?.find((controller) => controller.name === ownerName);
      if (!targetController) {
        const source = plannedEquipment.chains.find((chain) => isEngineeringControllerDevice(chain.device_type) && chain.hardware_name === ownerName);
        if (!source) continue;
        targetController = { name: source.hardware_name, interfaceType: source.interface_type, sensors: [], actuators: [] };
        (targetAssignment.tree ??= []).push(targetController);
      }
      const corrected = { ...moved, confidence: 1, reason: "Im Wizard als unzutreffend markiert und neu zugeordnet." };
      if (moved.deviceType === "SensorController") targetController.sensors.push(corrected);
      else targetController.actuators.push(corrected);
    }
    }
    for (const sourceAssignment of assignments) {
    const branchTargets = clusterEditValues[sourceAssignment.cluster_id]?.branchTargets ?? {};
    for (const [controllerName, targetClusterId] of Object.entries(branchTargets)) {
      if (!targetClusterId || targetClusterId === sourceAssignment.cluster_id) continue;
      const branchIndex = sourceAssignment.tree?.findIndex((branch) => branch.name === controllerName) ?? -1;
      if (branchIndex < 0) continue;
      const [branch] = sourceAssignment.tree!.splice(branchIndex, 1);
      const target = assignments.find((candidate) => candidate.cluster_id === targetClusterId);
      if (target && !target.tree?.some((candidate) => candidate.name === controllerName)) (target.tree ??= []).push(branch);
    }
    }
    for (const assignment of assignments) {
      const cluster = equipmentClusters.find(item => item.id === assignment.cluster_id)!;
      const warnings = equipmentClusterBusWarnings(reviewedEquipmentCluster(cluster, assignment, plannedEquipment.chains), assignment.network_id, assignment.network_label);
      if (!communicationSystemCounts.some(item => item.id === assignment.network_id && item.count > 0)) {
        warnings.push('Das gewählte Kommunikationssystem ist nicht aktiv. Bitte eine aktive Bustechnik auswählen.');
      }
      assignment.validation = { valid: warnings.length === 0, warnings };
    }
    return assignments;
  }, [clusterEditValues, communicationSystemCounts, equipmentClusters, plannedEquipment.chains, savedHmiSelections, savedFunctionalSelections, functionalExperience, functionalHistory, commandSource]);
  const equipmentOwnershipReady = equipmentClusterAssignments.every((assignment) => !assignment.selected || !(assignment.unassigned?.length));
  const equipmentClusterValidationReady = equipmentClusterAssignments.every((assignment) => !assignment.selected || assignment.validation?.valid !== false);
  const activeEquipmentCluster = equipmentClusters.find((cluster) => cluster.id === activeEquipmentClusterId)
    ?? equipmentClusters[0];
  const detectedDomainOption = domains.find((domain) => canonicalWizardDomain(domain.id) === detectedDomain.domain);
  const visibleSteps = [...questionnaireSteps, { id: "status", label: "Statusübersicht" }];
  const projectReady = projectName.trim().length > 0;
  const taskReady = taskText.trim().length > 0 || taskFiles.length > 0;
  const effectiveBusy = busy || submitting || documentIntakeBusy || referenceBusy || readingTaskAttachments || !wizardPreferencesReady || Boolean(wizardRestoreError);
  const questionnaireNavigationBusy = busy || submitting || referenceBusy || readingTaskAttachments || !wizardPreferencesReady || Boolean(wizardRestoreError);
  // Short structured commands already use the deterministic parser. Full text
  // documents and attachments use the existing local analysis once per source.
  const documentAnalysisRequired = wizardDocumentAnalysisRequired(taskText, primaryFiles.length,
    Boolean(plannedEquipment.documentReviewRequired));
  const documentAttemptKey = JSON.stringify([projectId, documentSourceIdentity]);
  const selectedArchitecture = architectureOption(networkArchitecture);
  const plannedNetworkConnections = plannedNetworkConnectionCount({
    architectureId: selectedArchitecture?.id,
    clusterAssignments: equipmentClusterAssignments,
    equipmentCounts,
  });
  const architectureReady = Boolean(
    selectedArchitecture
    && (networkArchitecture !== "hybrid_ai" || architectureAiProposal.trim()),
  );
  const architectureStepIndex = questionnaireSteps.findIndex((item) => item.id === "architecture");
  const clusterDiagnosticSignature = JSON.stringify({
    domain: previewDomain,
    mismatch: domainMismatch && !domainMismatchAccepted,
    clusters: equipmentClusterAssignments.map((assignment) => [
      assignment.cluster_id,
      assignment.network_id,
      assignment.devices,
      assignment.unassigned?.length ?? 0,
      assignment.validation?.warnings.length ?? 0,
    ]),
  });

  useEffect(() => {
    if (!plannedEquipment.chains.length || clusterDiagnosticRef.current === clusterDiagnosticSignature) return;
    clusterDiagnosticRef.current = clusterDiagnosticSignature;
    void writeWizardDiagnostic(domainMismatch && !domainMismatchAccepted ? "error" : "workflow", {
      projectId,
      runId,
      step: "equipment-clustering",
      event: domainMismatch && !domainMismatchAccepted ? "domain-evidence-conflict" : "cluster-preview-built",
      details: {
        selected_domain: selectedDomainId,
        effective_domain: previewDomain,
        evidence: detectedDomain,
        clusters: equipmentClusterGraphPrompt(equipmentClusterAssignments),
      },
    }).catch(() => {
      // Preview diagnostics must never interrupt the user's questionnaire.
    });
  }, [clusterDiagnosticSignature, detectedDomain, domainMismatch, domainMismatchAccepted, equipmentClusterAssignments, plannedEquipment.chains.length, previewDomain, projectId, runId, selectedDomainId]);

  function toggle(group: ChoiceGroup, optionId: string) {
    if (group.id === "technologies") {
      setSelectedTechnologies((current) => toggleSelection(current, optionId));
      manualTechnologyScopeRef.current = `${mode}:${selectedDomain?.id}`;
    }
  }

  function updateEquipmentCluster(clusterId: string, changes: {
    selected?: boolean;
    networkId?: string;
    busName?: string;
    owners?: Record<string, string>;
    verdicts?: Record<string, boolean>;
    branchTargets?: Record<string, string>;
    hmiSignals?: Record<string, boolean>;
      functionalSignals?: Record<string, boolean>;
  }) {
    setEquipmentClusterEdits((current) => {
      const values = current.source === equipmentClusterSource ? current.values : {};
      return {
        source: equipmentClusterSource,
        values: {
          ...values,
          [clusterId]: { ...values[clusterId], ...changes },
        },
      };
    });
  }

  function persistEquipmentLearning(
    records: Array<{ endpoint_name: string; controller_name: string; device_type?: string; accepted: boolean }>,
    source: string,
  ) {
    if (!records.length) return;
    void recordEquipmentAssignmentLearning({ domain: previewDomain, source, records }, projectId).then(() => {
      setAssignmentLearningRevision(current => current + 1);
    }).catch((error) => {
      setStatusError('Die Controller-Zuordnung bleibt im Entwurf erhalten. Nur das Lernen der Zuordnung konnte nicht gespeichert werden; eine erneute Zuordnung ist nicht erforderlich.');
      void writeWizardDiagnostic("error", {
        projectId,
        runId,
        step: "equipment-clustering",
        event: "assignment-learning-persistence-failed",
        details: error instanceof Error ? error.message : String(error),
      }).catch(() => undefined);
    });
  }

  async function reviewDocumentWithQwen() {
    if (documentIntakeBusy || !taskSource.trim()) return;
    documentAttemptRef.current = documentAttemptKey;
    documentRequestRef.current?.abort();
    const controller = new AbortController();
    documentRequestRef.current = controller;
    const source = documentSourceIdentity;
    const sourceRequestId = Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('');
    setDocumentIntakeBusy(true); setDocumentIntakeProgress('Lokale KI startet …'); setDocumentIntakeError(''); setDocumentIntake(null);
    // An explicit new review replaces prior review authority, even when the
    // source text is unchanged. Source/basis inputs remain available.
    setReviewedDocument(null); setReferenceDesign(null); setReferenceError('');
    setReferenceOriginDraft(emptyValueOriginDraft());
    setDocumentAnswers({ source: '', project: '', values: {} });
    setDocumentTechnologyAnswers({ source: '', project: '', mode, values: {} });
    setDocumentFunctions({ source: '', project: '', values: {} });
    setDocumentRoles({ source: '', project: '', values: {} });
    setDocumentMinimum(false);
    invalidateRestoredReferenceFailure(restoredIntakeFailures.current);
    try {
      completeWizardDocumentText(source);
      if (readActiveProjectId() !== projectId) throw new Error('Das aktive Projekt wurde gewechselt.');
      const sessionResponse = await requestReviewSession({ signal: controller.signal });
      if (!sessionResponse.ok) throw new Error('Die Dokumentauswertung konnte nicht vorbereitet werden.');
      const session = await sessionResponse.json();
      if (controller.signal.aborted || documentRequestRef.current !== controller || readActiveProjectId() !== projectId) return;
      const response = await fetchReviewMutation('/api/engineering/agent/document-intake', {
        signal: controller.signal,
        method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/x-ndjson', 'X-Project-ID': projectId,
          'X-Human-Review': 'confirmed', 'X-Review-CSRF': session.csrf_token },
        body: JSON.stringify({ source, source_request_id: sourceRequestId, source_name: primaryFiles.map(file => file.name).join(', ').slice(0, 180) || 'Projektbeschreibung' }),
      }, { isCurrent: () => readActiveProjectId() === projectId && documentRequestRef.current === controller, signal: controller.signal });
      const proposal = await readDocumentIntakeResponse(response, text => {
        if (!controller.signal.aborted && documentRequestRef.current === controller) setDocumentIntakeProgress(text);
      }, 2_000_000, controller.signal);
      if (controller.signal.aborted || documentRequestRef.current !== controller) return;
      if (readActiveProjectId() !== projectId || proposal.source_request_id !== sourceRequestId
          || !/^[0-9a-f]{64}$/.test(proposal.source_sha256) || !proposal.source_complete
          || proposal.source_chars !== Array.from(source).length || proposal.canonical_writes !== false || proposal.status !== 'REVIEW_REQUIRED') {
        throw new Error('Der Vorschlag gehört nicht zur vollständigen aktuellen Quelle.');
      }
      setDocumentIntake({ source, project: projectId, proposal });
    } catch (error) {
      if (!controller.signal.aborted && documentRequestRef.current === controller) {
        controller.abort();
        setDocumentIntakeError(documentRequestErrorMessage(error));
      }
    } finally {
      if (documentRequestRef.current === controller) { documentRequestRef.current = null; setDocumentIntakeBusy(false); }
    }
  }

  async function referenceAction(accept = false, mode: 'REAL_PROJECT' | 'EXAMPLE_PROJECT' = currentReference?.request.mode ?? 'EXAMPLE_PROJECT') {
    if (unboundEquipmentBasis || unboundCommunicationBasis || !communicationSystemReady) {
      setReferenceError('Bitte Basisangaben in Schritt 1 und Kommunikationsmengen in Schritt 2 bestätigen; offene Zuordnungen klären.');
      return;
    }
    if (effectiveBusy || !activeDocumentEquipment || (mode === 'EXAMPLE_PROJECT' && !referenceExample)) return;
    if (!accept) invalidateRestoredReferenceFailure(restoredIntakeFailures.current);
    if (!accept && mode === 'REAL_PROJECT') sourcePlanAttemptRef.current = { signature: referenceSignature, project: projectId, mode: referenceInput.mode };
    referenceRequestRef.current?.abort();
    const controller = new AbortController();
    referenceRequestRef.current = controller;
    const signature = referenceSignature;
    setReferenceBusy(true); setReferenceError('');
    setReferenceProgress(accept ? 'Referenzprüfung wird gespeichert …' : 'Lokale KI plant die vollständigen fachlichen Ketten …');
    try {
      const sha = async (value: string) => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value))), byte => byte.toString(16).padStart(2, '0')).join('');
      const sources: ReferenceSource[] = await Promise.all(referenceFiles.map(async (file, index) => {
        if (!file.content) throw new Error(`${file.name}: Die Referenz muss vollständig als Text gelesen werden.`);
        return { id: 'reference-' + index, name: file.name, role: 'REFERENCE_SUPPLEMENT', text: file.content,
          source_sha256: await sha(file.content), allowed_fields: ['function_hosts', 'ports', 'measurements', 'commands', 'communication'] };
      }));
      if (referenceClarification.trim()) sources.push({ id: 'user-clarification', name: 'Ergänzende Nutzeranforderung', role: 'USER_CLARIFICATION',
        text: referenceClarification, source_sha256: await sha(referenceClarification),
        allowed_fields: ['quantity', 'device_type', 'function_hosts', 'ports', 'measurements', 'commands', 'communication'] });
      if (communicationSystemCounts.length) {
        const text = 'Verbindliche Kommunikationssystemzahlen aus dem Wizard: ' + JSON.stringify(communicationSystemCounts);
        sources.push({ id: 'wizard-network-requirements', name: 'Kommunikationsvorgaben im Wizard', role: 'USER_CLARIFICATION',
          text, source_sha256: await sha(text), allowed_fields: ['ports', 'communication'] });
      }
      if (readActiveProjectId() !== projectId) throw new Error('Das aktive Projekt wurde gewechselt.');
      const sessionResponse = await requestReviewSession({ signal: controller.signal });
      if (!sessionResponse.ok) throw new Error('Die Referenzprüfung konnte nicht vorbereitet werden.');
      const session = await sessionResponse.json();
      if (controller.signal.aborted || referenceRequestRef.current !== controller || readActiveProjectId() !== projectId) return;
      if (accept && !currentReference) throw new Error('Der aktuelle Referenzentwurf fehlt.');
      const originReview = accept ? await valueOriginAcceptance(currentReference!, referenceOriginDraft, sha) : {};
      if (controller.signal.aborted || readActiveProjectId() !== projectId) return;
      const response = await fetchReviewMutation('/api/engineering/agent/document-reference-design' + (accept ? '/accept' : ''), {
        signal: controller.signal,
        method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/x-ndjson', 'X-Project-ID': projectId,
          'X-Human-Review': 'confirmed', 'X-Review-CSRF': session.csrf_token },
        body: JSON.stringify(accept ? { design_id: currentReference!.design_id, revision: currentReference!.revision,
          request_sha256: currentReference!.request_sha256, ...originReview } : { mode, prompt: `- Generierungsmodus: ${mode}\n`
            + sourceTask + (notes ? '\n' + notes : '')
            + `\n- Kommunikationssystem-Sollwerte: ${JSON.stringify(communicationSystemCounts)}`,
          source_request_id: crypto.randomUUID(), reference_sources: sources }),
      }, { isCurrent: () => readActiveProjectId() === projectId && referenceRequestRef.current === controller, signal: controller.signal });
      const record = await readDocumentIntakeResponse<ReferenceDesignRecord>(response, text => {
        if (!controller.signal.aborted && referenceRequestRef.current === controller) setReferenceProgress(text);
      }, 24_000_000, controller.signal);
      if (controller.signal.aborted || referenceRequestRef.current !== controller) return;
      if (readActiveProjectId() !== projectId || record.canonical_writes !== false || record.schema_version !== 1
          || record.source_sha256 !== activeDocumentEquipment.source_sha256 || !record.design_id
          || !['REVIEW_REQUIRED', 'ACCEPTED'].includes(record.status)) throw new Error('Die Referenzantwort passt nicht zur aktuellen vollständigen Quelle.');
      if (!accept) setReferenceOriginDraft(emptyValueOriginDraft());
      setReferenceDesign({ signature, project: projectId, mode: referenceInput.mode, record });
      // No canonical writes here. Starting the ordinary wizard is a separate
      // action and retains validate/review/apply, preflight and simulation.
    } catch (error) {
      if (!controller.signal.aborted && referenceRequestRef.current === controller) {
        controller.abort();
        setReferenceError(documentRequestErrorMessage(error, 'reference'));
      }
    } finally {
      if (referenceRequestRef.current === controller) { referenceRequestRef.current = null; setReferenceBusy(false); }
    }
  }

  function referenceResultReview() {
    const sourcePlan = currentReference?.request.mode === 'REAL_PROJECT';
    return <>
        {referenceBusy && <p role="status">{referenceProgress} <button className="button secondary tiny" type="button"
          onClick={() => { referenceRequestRef.current?.abort(); setReferenceError('Referenzprüfung abgebrochen.'); }}>Abbrechen</button></p>}
        {referenceError && <p role="alert">{referenceError}</p>}
        {currentReference && <>
          <p role="status">{sourcePlan ? (currentReference.status === 'ACCEPTED' ? 'Geräteplan übernommen' : 'Geräteplan zur Prüfung') : (currentReference.status === 'ACCEPTED' ? 'Referenzannahmen übernommen' : 'Referenzannahmen zur Prüfung')} · {currentReference.proposal.devices.length} Teilnehmerentwürfe · {currentReference.proposal.functions.length} Funktionen · {currentReference.proposal.communication.length} Kommunikationsbeziehungen</p>
          <details><summary>{sourcePlan ? 'Vollständigen Geräteplan mit Quellenbezug prüfen' : 'Alle Referenzannahmen mit Begründung prüfen'}</summary>
            <p>Belegart: REFERENCE_ASSUMPTION. Keine bestätigte Hardwareeignung, Verarbeitungsausführung oder funktionale Zeitbewertung.</p>
            <p>Hardware- und Zeitnachweise bleiben ungeprüft. Die Freigabe dieser Ergänzungen ersetzt weder Preflight noch die technische Qualifikation.</p>
            {(currentReference.qualification_findings?.length ?? 0) > 0 && <details><summary>Offene technische Nachweise ({currentReference.qualification_findings?.length})</summary>
              <ul>{currentReference.qualification_findings?.map((row, index) => <li key={index}>{row.target_ref} · {row.technology} · {row.parameter} · {row.value_role}: {String(row.finding.message ?? row.finding.code ?? 'Nachweis offen')}</li>)}</ul>
            </details>}
            <h4>Teilnehmer und Umfang</h4><ul>{currentReference.proposal.devices.map(row => <li key={row.id}>{row.quantity} × {row.name} · {row.kind}: {row.rationale}</li>)}</ul>
            <h4>Funktionszuordnung</h4><ul>{currentReference.proposal.functions.map(row => <li key={row.source_fact_id}>{row.source_fact_id} · {row.realization} · {row.executor_device_ids.join(', ') || row.realized_by_fact_ids.join(', ')}: {row.rationale}</li>)}</ul>
            <h4>Anschlüsse und technische Parameter</h4><ul>{currentReference.proposal.ports.map(row => <li key={row.id}>{row.device_id} · {row.technology} · {row.network_scope}: <EngineeringValueDetails title="Anschlussparameter" value={row.parameters} /> · {row.rationale}</li>)}</ul>
            <h4>Messgrößen und Stellbefehle</h4><ul>{currentReference.proposal.measurements.map((row, index) => <li key={'m' + index}>{row.device_id}: {row.measurement_id} · {row.rationale}</li>)}
              {currentReference.proposal.commands.map((row, index) => <li key={'c' + index}>{row.device_id}: <EngineeringValueDetails title="Stellbefehl" value={row.definition} /> · {row.rationale}</li>)}</ul>
            <h4>Daten und Empfänger</h4><ul>{currentReference.proposal.communication.map(row => <li key={row.id}>{row.producer_device_id} → {row.consumer_device_ids.join(', ')} · {row.signal_name}: <EngineeringValueDetails title="Signalkodierung" value={row.encoding} /> · {row.rationale}</li>)}</ul>
            <h4>Logische Daten innerhalb eines Controllers</h4><ul>{currentReference.proposal.functional_dependencies.map(row => <li key={row.id}>{row.producer_fact_id} → {row.consumer_fact_ids.join(', ')} · {row.signal_name} · {row.rationale}</li>)}</ul>
            <EngineeringValueDetails title="Vollständiger Entwurf und Herkunft aller Felder" value={currentReference} />
          </details>
          <ReferenceValueOriginReview record={currentReference} draft={referenceOriginDraft} disabled={effectiveBusy} onChange={setReferenceOriginDraft} />
          {currentReference.proposal.unresolved.length > 0 && <ul role="alert">{currentReference.proposal.unresolved.map((row, index) => <li key={index}>{row.message}</li>)}</ul>}
          {(currentReference.status === 'REVIEW_REQUIRED' || legacyValueOriginReviewRequired(currentReference)) && <button type="button" className="button secondary" disabled={effectiveBusy || !valueOriginReviewCanSubmit(currentReference, referenceOriginDraft)}
            onClick={() => void referenceAction(true)}>{sourcePlan ? 'Geprüften Geräteplan übernehmen' : 'Geprüfte Referenzannahmen übernehmen'}</button>}
        </>}
    </>;
  }

  function referenceReview() {
    return <section className="agent-cluster-review agent-reference-review" aria-label="Ergänzungen zur Quelle">
      <h3>Ergänzungen zur Quelle</h3>
      <label><input type="checkbox" disabled={effectiveBusy} checked={referenceExample} onChange={event => setReferenceExample(event.target.checked)} />
        <span>Fehlende Angaben als prüfbare Referenzannahmen ergänzen lassen</span></label>
      {referenceExample && <>
        <p>Originalquelle und Stückzahlen bleiben verbindlich. Ergänzungen bleiben Referenzannahmen.</p>
        <details className="agent-reference-options">
          <summary>Zusatzangaben{referenceClarification.trim() ? ' · Anforderung vorhanden' : ''}{referenceFiles.length ? ` · ${referenceFiles.length} Referenzdatei${referenceFiles.length === 1 ? '' : 'en'}` : ''}</summary>
          <div className="agent-reference-options-fields">
        <p>Die Originalquelle bleibt erhalten. Ergänzende Referenzen bestimmen keine neuen Stückzahlen. Neue Auslegungsdaten bleiben Referenzannahmen, auch nach ihrer Übernahme.</p>
        <label>Ergänzende Nutzeranforderung<textarea aria-label="Ergänzende Nutzeranforderung" rows={3} disabled={effectiveBusy} value={referenceClarification} onChange={event => setReferenceClarification(event.target.value)} /></label>
        <label>Ergänzende Referenzdatei<input aria-label="Ergänzende Referenzdatei" type="file" accept=".txt,.md,.json,.csv" multiple disabled={effectiveBusy}
          onChange={event => { void handleTaskFiles(event.target.files, 'reference'); event.currentTarget.value = ''; }} /></label>
        {referenceFiles.length > 0 && <ul>{referenceFiles.map(file => <li key={file.name}>{file.name} · {file.content?.length.toLocaleString('de-DE')} Zeichen · nur Funktionszuordnung, Anschlüsse, Messdaten, Befehle und Kommunikation
          <button type="button" disabled={effectiveBusy} onClick={() => setTaskFiles(taskFiles.filter(item => item !== file))}>Referenz entfernen</button></li>)}</ul>}
          </div>
        </details>
        <button type="button" className="button secondary" disabled={effectiveBusy || !activeDocumentEquipment} onClick={() => void referenceAction()}>NIS-Referenzentwurf erstellen</button>
        {!activeDocumentEquipment && <p>Die vollständigen Dokumentbefunde zuerst prüfen und übernehmen.</p>}
        {referenceResultReview()}
      </>}
      {!referenceExample && activeDocumentEquipment && !referenceBusy && !currentReference && <button type="button" className="button secondary" disabled={effectiveBusy || !communicationSystemReady || (domainMismatch && !domainMismatchAccepted)} onClick={() => void referenceAction(false, 'REAL_PROJECT')}>{referenceError ? 'Geräteplan erneut erstellen' : 'Geräteplan aus Quelle erstellen'}</button>}
      {!referenceExample && (referenceBusy || referenceError || currentReference) && referenceResultReview()}
    </section>;
  }

  async function handleTaskFiles(files: FileList | File[] | null, source: TaskAttachment["source"] = "task") {
    const selected = Array.from(files ?? []).slice(0, MAX_TASK_ATTACHMENTS);
    if (!selected.length || taskAttachmentRequest.current) return false;
    const controller = new AbortController();
    taskAttachmentRequest.current = controller;
    setReadingTaskAttachments(true);
    setTaskAttachmentError('');
    try {
      const attachments: TaskAttachment[] = [];
      for (const file of selected) {
        attachments.push(await readTaskAttachment(file, source, projectId, controller.signal));
        if (controller.signal.aborted || readActiveProjectId() !== projectId) return false;
      }
      const merged = mergeTaskAttachments(taskFiles, attachments);
      completeWizardDocumentText(merged.map(file => file.content ?? '').join('\n'));
      if (source !== 'reference') {
        const nextSource = documentRequestSource(taskText, merged.filter(file => file.source !== 'reference').map(formatTaskAttachment));
        restoredDocumentSourceEditIntentRef.current = restoredDocumentSourceEditIntent(restoredDocumentSourceBaselineRef.current, { projectId, mode, source: nextSource });
      }
      setTaskFiles(merged);
      setTaskAttachmentError('');
      return true;
    } catch (error) {
      if (!controller.signal.aborted) setTaskAttachmentError(error instanceof Error ? error.message : 'Die Datei konnte nicht vollständig gelesen werden.');
      return false;
    } finally {
      if (taskAttachmentRequest.current === controller) taskAttachmentRequest.current = null;
      if (!taskAttachmentRequest.current) setReadingTaskAttachments(false);
    }
  }

  function selectNetworkArchitecture(id: NetworkArchitectureId) {
    manualNetworkArchitectureRef.current = true;
    setNetworkArchitecture(id);
    if (id !== "hybrid_ai") setArchitectureAiProposal("");
  }

  function generateHybridArchitecture() {
    const technologies = technologyGroup.options
      .filter((option) => selectedTechnologies.includes(option.id))
      .map((option) => option.label)
      .join(", ");
    manualNetworkArchitectureRef.current = true;
    setNetworkArchitecture("hybrid_ai");
    setArchitectureAiProposal(
      `Kombiniere Variante 2 und 3. Ordne lokale, echtzeit- und regelungskritische Sensoren/Aktoren dem fachlich zuständigen Controller zu. ` +
      `Binde zentrale, diagnoseorientierte oder hochbandbreitige Teilnehmer direkt an ein System-Gateway an. ` +
      `Begründe jede Direktanbindung anhand von Semantik, Safety, Latenz und Bandbreite${technologies ? ` für ${technologies}` : ""}. ` +
      `Beruecksichtige angehaengte Architektur-Evidence wie PDF, PowerPoint, Bilder, Diagramme und Textauszuege als Quelle fuer Cluster, Knoten und Verbindungen.`,
    );
  }

  async function sendWizardOperation(
    action: WizardCommand['action'], text: string, input?: AgentInput,
    start?: { runId: string; context: AgentWizardContext; target: typeof wizardTargets[number]; attempt?: WizardStartAttempt },
    automatic = false,
  ) {
    if (!automatic) setResumePassive(false);
    if (commandInFlightRef.current) {
      traceWizardDiagnostic('workflow', { projectId, runId: start?.runId ?? runId, step: 'command',
        event: 'wizard-command-not-dispatched', details: { action, reason: 'command-in-flight' } });
      return false;
    }
    if (readActiveProjectId() !== projectId) throw new Error('Das Projekt wurde gewechselt. Diesen Auftrag im zugehörigen Projekt öffnen.');
    const activeRunId = start?.runId ?? runId;
    const revision = requestRevisionRef.current ?? wizardRequestRevision(workflow?.context, activeRunId);
    // A response may be lost after commit. Retrying the same intent retains its
    // original operation and revision even if a status poll saw the new revision.
    const requestSignature = JSON.stringify({ action, run: activeRunId, input, text: action !== 'CONTINUE' ? text : undefined, automatic });
    const generatedContext = start ? { ...start.context, engineering_wizard_settings: {
      project_name: start.context.project_name, model_type: start.context.model_type,
      scope_ids: start.context.scope_ids, process_ids: start.context.process_ids,
      bus_participant_limits: normalizeEngineeringWizardSettings(workflow?.context.engineering_wizard_settings).bus_participant_limits,
    } } : undefined;
    const candidateCommand = pendingCommandRef.current?.signature === requestSignature ? pendingCommandRef.current.command : {
      action, run_id: activeRunId, operation_id: crypto.randomUUID(),
      ...(action !== 'START' && revision ? { request_revision: revision } : {}),
      ...(start ? { target: start.target, wizard_context: generatedContext } : {}),
      ...(automatic ? { automatic: true } : {}),
    } satisfies WizardCommand;
    const candidatePacket: WizardStartPacket | undefined = action === 'START' && start?.attempt
      ? { text, ...(input ? { input } : {}), command: candidateCommand, context: start.context, target: start.target, runId: activeRunId }
      : undefined;
    const packet = candidatePacket ? retainWizardStartPacket(start!.attempt!, candidatePacket) : undefined;
    const command = packet?.command ?? candidateCommand;
    const dispatchText = packet?.text ?? text;
    const dispatchInput = packet?.input ?? input;
    const signature = packet ? JSON.stringify({ action, packet }) : requestSignature;
    pendingCommandRef.current = { signature, command };
    commandInFlightRef.current = true;
    workflowEpochRef.current += 1;
    const commandStartedAt = globalThis.performance.now();
    const commandDiagnostic = { action, operation_id: command.operation_id, request_revision: command.request_revision ?? null };
    traceWizardDiagnostic('workflow', { projectId, runId: activeRunId, step: 'command',
      event: 'wizard-command-dispatched', details: commandDiagnostic });
    try {
      await sendWizardMessage({ text: dispatchText }, { body: { wizard_command: command, ...(dispatchInput ? { input: dispatchInput } : {}) } });
      if (!acceptedOperationsRef.current.has(command.operation_id)) {
        // The SDK reports transport errors in state instead of rejecting its
        // promise. A lost response may still have committed this operation.
        const saved = await readConversation(projectId, undefined, undefined, { fresh: true });
        const receipt = wizardReceipt({ type: 'CONTEXT', wizard_receipt: saved.data.wizard_operations?.[command.operation_id] }, activeRunId);
        if (receipt?.operation_id === command.operation_id) {
          acceptedOperationsRef.current.add(command.operation_id);
          workflowEpochRef.current += 1;
          if (!requestRevisionRef.current || requestRevisionRef.current === command.request_revision || requestRevisionRef.current === receipt.request_revision)
            requestRevisionRef.current = receipt.request_revision;
        } else if (command.action !== 'START' && saved.data.wizard_request?.run_id === activeRunId
          && typeof saved.data.wizard_request.revision === 'string'
          && saved.data.wizard_request.revision !== command.request_revision) {
          // Another tab changed the request. With no committed receipt for this
          // operation, the old revision cannot be retried successfully. Keep
          // the user's input and let the next deliberate attempt use the new one.
          if (pendingCommandRef.current?.command.operation_id === command.operation_id) pendingCommandRef.current = null;
          requestRevisionRef.current = saved.data.wizard_request.revision;
          workflowEpochRef.current += 1;
          throw new Error('Der Auftrag wurde inzwischen geändert. Ihre Eingabe bleibt erhalten. Prüfen Sie den aktuellen Stand und versuchen Sie es erneut.');
        }
      }
      if (!acceptedOperationsRef.current.has(command.operation_id)) throw new Error('Der Server hat diese Änderung nicht bestätigt. Ihre Eingabe bleibt erhalten; aktuellen Stand prüfen und erneut versuchen.');
      traceWizardDiagnostic('workflow', { projectId, runId: activeRunId, step: 'command',
        event: 'wizard-command-accepted', details: { ...commandDiagnostic, accepted_revision: requestRevisionRef.current ?? null,
          elapsed_ms: Math.round(globalThis.performance.now() - commandStartedAt) } });
      if (pendingCommandRef.current?.command.operation_id === command.operation_id) pendingCommandRef.current = null;
      return true;
    } catch (error) {
      traceWizardDiagnostic('error', { projectId, runId: activeRunId, step: 'command',
        event: 'wizard-command-failed', details: { ...commandDiagnostic,
          receipt_observed: acceptedOperationsRef.current.has(command.operation_id),
          elapsed_ms: Math.round(globalThis.performance.now() - commandStartedAt),
          error_type: error instanceof Error ? error.name : 'UnknownError' } });
      throw error;
    } finally {
      commandInFlightRef.current = false;
      const epoch = workflowEpochRef.current;
      // The server receipt, not an attempted send, acknowledges the operation.
      void getWorkflowSummary(projectId, { fresh: true }).then(nextWorkflow => {
        if (wizardRunRef.current !== activeRunId || epoch !== workflowEpochRef.current) return;
        setWorkflow(nextWorkflow);
        requestRevisionRef.current = wizardRequestRevision(nextWorkflow.context, activeRunId) ?? requestRevisionRef.current;
        window.dispatchEvent(new Event(WORKFLOW_CHANGED_EVENT));
      }).catch(() => undefined);
    }
  }

  async function submitQuestionnaire() {
    traceWizardDiagnostic('workflow', { projectId, runId: 'none', step: 'status-overview', event: 'wizard-start-clicked',
      details: { blocker_count: startBlockers.length, busy: effectiveBusy, architecture_selected: Boolean(selectedArchitecture) } });
    if (effectiveBusy || startBlockers.length || !selectedArchitecture) {
      traceWizardDiagnostic('workflow', { projectId, runId: 'none', step: 'status-overview', event: 'wizard-start-blocked',
        details: { busy: effectiveBusy, architecture_selected: Boolean(selectedArchitecture),
          blockers: startBlockers.map(blocker => ({ step: blocker.step, reason: blocker.text.slice(0, 240) })) } });
      return;
    }
    if (commandInFlightRef.current) {
      setStatusError('Ein anderes Kommando läuft noch. Die Eingaben bleiben erhalten; danach erneut starten.');
      return;
    }
    const startLifecycle: WizardStartLifecycle = { generation: wizardStartLifecycleRef.current, projectId, mode };
    const startSubmissionSequence = ++startSubmissionSequenceRef.current;
    setSubmitting(true);
    const selectedTechnologyValues = technologyGroup.options
      .filter((option) => selectedTechnologies.includes(option.id))
      .map((option) => option.value);
    const selectedScopeValues = SCOPE_GROUP.options.filter((option) => scope.includes(option.id)).map((option) => option.value);
    const selectedProcessValues = PROCESS_GROUP.options.filter((option) => process.includes(option.id)).map((option) => option.value);
    const parameterSummary = parameterMode === "defaults"
      ? "Technologie-Defaults verwenden"
      : `Nutzerdefiniert: Bitrate=${customParameters.bitrate || "Default"}; Payload=${customParameters.payload || "Default"}; Cycle=${customParameters.cycleMs || "Default"} ms; SamplePoint=${customParameters.samplePoint || "Default"} %`;
    const note = notes.trim() ? `- Weitere Hinweise: ${notes.trim()}\n` : "";
    const attachments = primaryFiles.length
      ? `\n\nAufgaben-Anlagen:\n${primaryFiles.map((file) => formatTaskAttachment(file)).join("\n")}`
      : "";
    const confirmedTaskText = acceptedReference ? taskText : selectSensorMeasurements(taskText, resolvedSensorMeasurements);
    const confirmedTaskSource = `${confirmedTaskText}\n${primaryFiles.map(formatTaskAttachment).join("\n")}`;
    const concreteTask = `${confirmedTaskText.trim() || "Aufgabe wurde als Datei uebergeben."}${attachments}${activeDocumentEquipment ? `\n${DOCUMENT_EQUIPMENT_MARKER}${JSON.stringify(activeDocumentEquipment)}` : ""}${referenceMarker ? `\n${referenceMarker}` : ""}`;
    let nextRunId = crypto.randomUUID();
    let confirmedAt = new Date().toISOString();
    const topologyKnowledge = topologyClusterKnowledgeSummary(projectId, mode === "can" ? selectedIndustry : selectedDomain?.id ?? selectedIndustry);
    const nextContext: AgentWizardContext = {
      attachments: taskFiles.map((file) => ({ kind: file.kind, name: file.name, size: file.size, source: file.source })),
      confirmed_at: confirmedAt,
      industry: mode === "can" ? "Aus Projektkontext ableiten" : selectedDomain?.label ?? selectedIndustry,
      model_type: mode === "can" ? selectedIndustry : selectedDomain?.id ?? selectedIndustry,
      mode,
      network_architecture: {
        ai_proposal: architectureAiProposal.trim(),
        approved: true,
        approved_at: confirmedAt,
        id: selectedArchitecture.id,
        label: selectedArchitecture.label,
        rules: selectedArchitecture.rules,
      },
      notes: notes.trim(),
      parameters: parameterSummary,
      process: selectedProcessValues,
      process_ids: process,
      project_id: projectId,
      project_name: projectName.trim(),
      run_id: nextRunId,
      scope: selectedScopeValues,
      scope_ids: scope,
      task: confirmedTaskText.trim() || "Aufgabe wurde als Datei übergeben.",
      technologies: selectedTechnologyValues,
      hardware_counts: equipmentCounts,
      communication_system_counts: communicationSystemCounts,
      planned_network_connections: plannedNetworkConnections,
      system_cluster_assignments: equipmentClusterAssignments,
      topology_cluster_knowledge: topologyKnowledge,
    };
    const target = [...wizardTargets].reverse().find(id => scope.includes(id)) ?? 'engineering_model';
    const attempt = reuseWizardStartAttempt(wizardStartIntent(nextContext, concreteTask, target), startAttemptRef.current,
      { runId: nextRunId, confirmedAt });
    const newStartAttempt = attempt !== startAttemptRef.current;
    const retryingFrozenStart = !newStartAttempt && attempt.packet !== undefined;
    try {
      if (!retryingFrozenStart) await flushIntake();
    } catch {
      if (startSubmissionSequence === startSubmissionSequenceRef.current) setSubmitting(false);
      return;
    }
    if (!wizardStartLifecycleMatches(startLifecycle, { generation: wizardStartLifecycleRef.current,
        projectId: readActiveProjectId(), mode })) {
      if (startSubmissionSequence === startSubmissionSequenceRef.current) setSubmitting(false);
      return;
    }
    setResumePassive(false);
    setStatusError('');
    startAttemptRef.current = attempt;
    nextRunId = attempt.runId;
    confirmedAt = attempt.confirmedAt;
    nextContext.run_id = nextRunId;
    nextContext.confirmed_at = confirmedAt;
    nextContext.network_architecture!.approved_at = confirmedAt;
    const clusterSummary = equipmentClusterSummary(equipmentClusterAssignments);
    const prompt =
      "Strukturierte Vorgaben fuer den Engineering-Agenten:\n" +
        `- Generierungsmodus: ${acceptedReference?.request.mode ?? 'REAL_PROJECT'}\n` +
        `- Lauf-ID: ${nextRunId}\n` +
        `- Projektname: ${projectName.trim()}\n` +
        `- Abfrage erfolgt: true\n` +
        `- Abfrage-Modus: ${mode === "can" ? "reduziert fuer CAN/CAN-FD" : "vollstaendig"}\n` +
        `- Industrie: ${mode === "can" ? "aus Projektkontext ableiten" : selectedDomain?.label ?? selectedIndustry}\n` +
        `- Projekt-Modelltyp: ${mode === "can" ? selectedIndustry : selectedDomain?.id ?? selectedIndustry}\n` +
        `- Core-Modellkette: HardwareNode -> HardwareInterface -> FunctionalInterface -> TechnologyBinding -> TransportUnit -> PayloadElement\n` +
        `- Netzwerktechnologien: ${selectedTechnologyValues.length ? selectedTechnologyValues.join("; ") : "nicht vorgegeben, passende Technologien aus der gewaehlten Industrie verwenden"}\n` +
        `- Kommunikationssystem-Sollwerte: ${JSON.stringify(communicationSystemCounts)}\n` +
        `- Geplante Netzwerkverbindungen: ${plannedNetworkConnections}\n` +
        `- Systemcluster-Netzvorgaben: ${clusterSummary || "keine explizite Clusterbindung"}\n` +
        `- Bus-Teilnehmergrenzen: ${JSON.stringify(normalizeEngineeringWizardSettings(workflow?.context.engineering_wizard_settings).bus_participant_limits)}\n` +
        (Object.keys(selectedActuatorCommands).length ? `- Aktor-Befehle: ${JSON.stringify(selectedActuatorCommands)}\n` : '') +
        `- Funktionaler Generierungsvertrag: sensor-actuator-v1\n` +
        // A typed reference plan already fixes concrete ports and recipients.
        // Legacy template suggestions may not add extra display/status routes.
        `- Systemcluster-Graph: ${JSON.stringify(acceptedReference ? [] : equipmentClusterGraphPrompt(equipmentClusterAssignments, networkArchitecture))}\n` +
        `- Topologie-Cluster-Profil: ${topologyKnowledge.profile}\n` +
        `- Topologie-Cluster-Regeln: ${topologyKnowledge.ruleSummary.join("; ") || "generische Systemnaehe verwenden"}\n` +
        `- Gelernte Topologie-Nachbarschaften: ${topologyKnowledge.lessonSummary.join("; ") || "noch keine Projektkorrekturen gelernt"}\n` +
        `- RAG-Controller-Zuordnungen: ${learnedEquipmentAssignments.length} wiederverwendet aus ${assignmentLearningCorpusSize} Projekt(en)\n` +
        `- Netzarchitektur-ID: ${selectedArchitecture.id}\n` +
        `- Netzarchitektur: ${selectedArchitecture.label}\n` +
        `- Netzarchitektur-Regeln: ${selectedArchitecture.rules}\n` +
        `- TX/RX-Freigabe: Funktionspartner und Signalauswahl gemeinsam mit dem Wizard-Auftrag durch Nutzer zur Modellprüfung bestätigt\n` +
        `- Netzarchitektur-Freigabe: gemeinsam mit dem Engineering-Auftrag durch den Nutzer bestätigt am ${confirmedAt}\n` +
        `- Hardware-Sollwerte: ${JSON.stringify(equipmentCounts)}\n` +
        `- Vollstaendigkeitsprinzip: Nur benannte und bestätigte Geräte verwenden. Fehlende Geräte, Anschlüsse und funktionale Anforderungen als offene Entscheidungen behandeln; keine Beispielgeräte ergänzen.\n` +
        `${architectureAiProposal.trim() ? `- KI-Architekturvorgabe: ${architectureAiProposal.trim()}\n` : ""}` +
        `- Parameter: ${parameterSummary}\n` +
        `- Workflowumfang: ${selectedScopeValues.length ? selectedScopeValues.join("; ") : "nicht vorgegeben, Ziel aus Nutzeranfrage ableiten"}\n` +
        `- Arbeitsweise: ${selectedProcessValues.length ? selectedProcessValues.join("; ") : "nicht vorgegeben, vorsichtig mit Review-Gate arbeiten"}\n` +
        note +
        "\nKonkrete Aufgabe des Nutzers, per Wizard-Uebernehmen bestaetigt:\n" +
        `${concreteTask}\n\n` +
        "Verbindliche Kanonisierung bei der Projektanlage: Pruefe vor jeder Hardware-Anlage vorhandene Systeme und verwende fachlich gleichwertige Hardware wieder. ADAS, Fahrerassistenz und Driver Assistance sind kontrollierte Synonyme desselben Systems. Eine gemeinsame Endung wie ECU ist kein Dublettenkriterium; fachlich verschiedene Systeme wie Abgasnachbehandlung und Airbag bleiben getrennt. Unterobjekte muessen an der wiederverwendeten kanonischen Hardware-ID angelegt werden.\n\n" +
        "Verbindliche Systemcluster-Regel: Ausgewaehlte Cluster bilden fachliche Systemrahmen. Sensoren, Aktoren, Steuerungen, Interfaces, Nachrichten und Signale desselben Clusters muessen zusammen bewertet, auf das gewaehlte Netz abgebildet und bei Kapazitaetsproblemen als zusammenhaengendes System verteilt werden.\n\n" +
        "Verbindlicher Kommunikationsplan: Jede Nachricht bekommt vor der Modellfreigabe ihren Zweck und ihre Empfaenger. Sensorwerte und Aktorrueckmeldungen gehen an den zugeordneten Controller, Befehle an den Aktor. Externe Empfaenger und Diagnosewege nur bei bestaetigtem Bedarf vorsehen; lokale Werte bleiben lokal. Ungeklaerte Empfaenger sind offene Entscheidungen.\n\n" +
        "Verbindliche Anzeige-Routing-Regel: Nur in hmi_routes.signals eingeschaltete Funktionsausgaenge werden zur jeweiligen Anzeige geroutet. excluded_signals sind ausgeschaltet und duerfen nicht durch automatische Empfaengerdefaults wieder hinzugefuegt werden. Lokale Berechnungen, Sensor-/Aktor-Kommunikation und andere bestaetigte Funktionsempfaenger bleiben erhalten. Bei gemeinsamer Nachricht ist eine abweichende Signalteilmenge nur mit eigenem expliziten Payload zulaessig; keine DLC-Verkleinerung ohne neue Kodierung.\n\n" +
        "Verbindliche Topologie-Regel: Systemrahmen sind kompakte Nachbarschaftsgruppen, keine ueber den ganzen View gezogenen Container. Ordne fachlich verwandte Rahmen nebeneinander an, fuehre Leitungen innerhalb und zwischen benachbarten Rahmen lokal, und gib Korrekturen des Nutzers als abstrakte Cluster-Nachbarschaften an den RAG-Kontext zurueck.\n\n" +
        "Starte jetzt die Analyse und arbeite selbststaendig bis zum genannten Zielzustand. Verwende nur ausdruecklich gewaehlte Defaults. Fehlende Geraeteidentitaeten, Anschluesse, Empfaenger und Kodierungen bleiben offene Entscheidungen. Frage bei fachlichen Entscheidungen oder Human Review erneut.";
    nextContext.agent_prompt = prompt;
    // Receipt correlation needs the intended run before dispatch. It is not
    // yet an accepted execution and must not activate polling/continuation.
    wizardRunRef.current = nextRunId;
    if (newStartAttempt) {
      requestRevisionRef.current = undefined;
      pendingCommandRef.current = null;
      acceptedOperationsRef.current.clear();
    }
    traceWizardDiagnostic('workflow', { projectId, runId: nextRunId, step: 'status-overview',
      event: 'context-prepared', details: { scope_ids: nextContext.scope_ids, process_ids: nextContext.process_ids,
        source_characters: confirmedTaskSource.length, attachment_count: taskFiles.length } });
    try {
      await acceptWizardStart(
        () => sendWizardOperation('START', prompt, undefined, { runId: nextRunId, context: nextContext, target, attempt }),
        () => {
          if (!wizardStartLifecycleMatches(startLifecycle, { generation: wizardStartLifecycleRef.current,
              projectId: readActiveProjectId(), mode }))
            throw new Error('Der Auftrag wurde angenommen. Der aktuelle Projekt- oder Moduskontext hat sich geändert; zum Fortsetzen den Auftrag erneut öffnen.');
          const startedPacket = attempt.packet as WizardStartPacket | undefined;
          if (!startedPacket) throw new Error('Der bestätigte START-Auftrag enthält kein gespeichertes Versandpaket.');
          setTaskText(confirmedTaskText);
          setRunId(startedPacket.runId);
          stepNavigationIntentRef.current += 1;
          workflowEpochRef.current += 1;
          setWizardConversation(null);
          setReviewProposal(null);
          setSubmittedAt(Date.now());
          setSubmittedContext(startedPacket.context);
          activateEngineeringAgentWizardSession(startedPacket.context.project_id);
          setPhase('status');
          setStep(questionnaireSteps.length);
          workflowSignatureRef.current = '';
          loggedQuestionRef.current = '';
          missingResponseLogRef.current = false;
          missingQuestionSignatureRef.current = '';
          startAttemptRef.current = null;
          window.sessionStorage.removeItem(projectIntakeKey(projectId));
        },
      );
      // Learning is optional. It starts only after START acceptance, cannot
      // hold up submission, and never requests a second ownership decision.
      const acceptedAssignments = equipmentClusterAssignments.flatMap(assignment => assignment.selected
        ? (assignment.tree ?? []).flatMap(controller => [
          ...controller.sensors.map(leaf => ({ endpoint_name: leaf.name, controller_name: controller.name, device_type: leaf.deviceType, accepted: true })),
          ...controller.actuators.map(leaf => ({ endpoint_name: leaf.name, controller_name: controller.name, device_type: leaf.deviceType, accepted: true })),
        ]) : []);
      if (acceptedAssignments.length) {
        const learningStartedAt = globalThis.performance.now();
        traceWizardDiagnostic('workflow', { projectId, runId: nextRunId, step: 'agent-start',
          event: 'wizard-assignment-learning-began', details: { assignment_count: acceptedAssignments.length } });
        void recordEquipmentAssignmentLearning({ domain: previewDomain, source: 'wizard-submission',
          records: acceptedAssignments }, projectId).then(() => {
          traceWizardDiagnostic('workflow', { projectId, runId: nextRunId, step: 'agent-start',
            event: 'wizard-assignment-learning-finished',
            details: { elapsed_ms: Math.round(globalThis.performance.now() - learningStartedAt) } });
        }).catch(() => {
          traceWizardDiagnostic('error', { projectId, runId: nextRunId, step: 'agent-start',
            event: 'assignment-learning-persistence-failed', details: { assignment_count: acceptedAssignments.length,
              execution_accepted: true, assignment_preserved: true } });
        });
      }
    } catch (error) {
      if (!wizardStartLifecycleMatches(startLifecycle, { generation: wizardStartLifecycleRef.current,
          projectId: readActiveProjectId(), mode })) return;
      const rawMessage = error instanceof Error ? error.message : 'Der Popup-Agent konnte nicht gestartet werden.';
      setStatusError(agentErrorText(rawMessage));
      traceWizardDiagnostic('error', { projectId, runId: nextRunId, step: 'popup-agent',
        event: 'popup-agent-start-failed', details: { error_type: error instanceof Error ? error.name : 'UnknownError' } });
    } finally {
      // Submission ownership is independent of view activation lifetime.
      if (startSubmissionSequenceRef.current === startSubmissionSequence) setSubmitting(false);
    }
  }

  async function submitLinkedDraft() {
    if (draftStartRef.current || effectiveBusy || !linkedDraftStatus?.ready || !projectName.trim() || !scope.length) return;
    try {
      await persistProjectName(projectName, projectNameEditRevisionRef.current);
    } catch {
      return;
    }
    draftStartRef.current = true;
    setSubmitting(true); setStatusError('');
    const nextRunId = crypto.randomUUID();
    try {
      const response = await fetch('/api/engineering/agent/project-draft/workflow-request', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-ID': projectId },
        body: JSON.stringify({ draft_id: linkedDraftId, revision: linkedDraftStatus.revision,
          run_id: nextRunId, project_name: projectName.trim(), scope_ids: scope }),
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.findings?.[0]?.message ?? 'Der Entwurf kann noch nicht gestartet werden.');
      if (readActiveProjectId() !== projectId) throw new Error('Das aktive Projekt wurde gewechselt.');
      const nextContext = result.data.context as AgentWizardContext;
      if (nextContext.project_id !== projectId || nextContext.run_id !== nextRunId) throw new Error('Der vorbereitete Auftrag gehört nicht zu diesem Projekt.');
      const target = wizardTargets.find(value => value === result.data.target);
      if (!target) throw new Error('Ungültiges Workflowziel.');
      setRunId(nextRunId); wizardRunRef.current = nextRunId; requestRevisionRef.current = undefined;
      workflowEpochRef.current += 1; pendingCommandRef.current = null; acceptedOperationsRef.current.clear();
      setWizardConversation(null); setReviewProposal(null); setSubmittedAt(Date.now()); setSubmittedContext(nextContext);
      stepNavigationIntentRef.current += 1;
      activateEngineeringAgentWizardSession(projectId); setPhase('status'); setStep(questionnaireSteps.length);
      workflowSignatureRef.current = ''; loggedQuestionRef.current = ''; missingResponseLogRef.current = false;
      missingQuestionSignatureRef.current = '';
      await sendWizardOperation('START', result.data.prompt, undefined, { runId: nextRunId, context: nextContext, target });
    } catch (error) {
      setStatusError(agentErrorText(error instanceof Error ? error.message : 'Der Workflow konnte nicht gestartet werden.'));
    } finally { draftStartRef.current = false; setSubmitting(false); }
  }

  async function handlePrimary() {
    if (phase === 'questionnaire' && step === questionnaireSteps.length) {
      void submitQuestionnaire();
      return;
    }
    if (questionnaireSteps[step]?.id === "project" && (!projectReady || !taskReady)) return;
    if (questionnaireSteps[step]?.id === "architecture" && !architectureReady) return;
    await navigateQuestionnaireStep(Math.min(step + 1, questionnaireSteps.length));
  }

  async function finishWizard() {
    if (agentPending || routingReviewBusy || supplementBusy || routingReviewPending || runPaused) return;
    let completedResultsHref: string | undefined;
    try {
      const response = await fetch(`/api/engineering/agent/runs/${encodeURIComponent(runId)}/finish`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-ID': projectId },
        body: JSON.stringify({ request_revision: requestRevisionRef.current ?? wizardRequestRevision(workflow?.context, runId) }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error ?? result.findings?.[0]?.message ?? 'Der Auftrag ist noch nicht vollständig abgeschlossen.');
      if (readActiveProjectId() !== projectId || result.project_id !== projectId) {
        throw new Error('Das aktive Projekt wurde gewechselt. Bitte den abgeschlossenen Auftrag in seinem Projekt öffnen.');
      }
      const finishedWorkflow = result as WorkflowState;
      const requestedTarget = (finishedWorkflow.context.wizard_request as { target?: string } | undefined)?.target;
      if (requestedTarget && wizardTargets.indexOf(requestedTarget as WorkflowStepId) >= wizardTargets.indexOf('simulation')
        && ['COMPLETE', 'APPROVED', 'WARNING'].includes(finishedWorkflow.statuses.simulation)) {
        // The authoritative finish receipt deliberately contains no snapshot details.
        // Failure of this optional metadata read must not undo an accepted finish.
        const persisted = await getWorkflowSnapshots(projectId).catch(() => null);
        const latest = selectSimulationSnapshot(persisted?.simulations ?? []);
        completedResultsHref = latest?.status === 'COMPLETED' && !latest.is_outdated
          ? `/studio/results?snapshot=${encodeURIComponent(latest.id)}` : '/studio/results';
      }
    } catch (error) {
      setStatusError(error instanceof Error ? error.message : "Der Agent-Auftrag konnte nicht abgeschlossen werden.");
      return;
    }
    finishEngineeringAgentWizardSession(projectId);
    void writeWizardDiagnostic("workflow", {
      projectId,
      runId: runId || submittedContext?.run_id || "without-run-id",
      step: "status-overview",
      event: "popup-finished-by-user",
      details: "Die temporäre Rückkehr zum Engineering-Auftrag wurde beendet.",
    }).catch(() => undefined);
    onFinish?.();
    if (completedResultsHref && readActiveProjectId() === projectId) window.location.assign(withProjectParam(completedResultsHref, projectId));
  }

  async function cancelWizardRun() {
    if (cancelBusy) return;
    const activeRunId = runId || submittedContext?.run_id || "without-run-id";
    try {
      const canceledWorkflow = await requestWizardCancellation(projectId, activeRunId, {
        requestRevision: requestRevisionRef.current ?? wizardRequestRevision(workflow?.context, activeRunId),
        onConfirmed: () => {
          setCancelBusy(true);
          setStatusError("");
          stopWizardMessage();
        },
      });
      if (!canceledWorkflow) return;
      setWorkflow(canceledWorkflow);
      finishEngineeringAgentWizardSession(projectId);
      void writeWizardDiagnostic("workflow", {
        projectId,
        runId: activeRunId,
        step: "status-overview",
        event: "popup-canceled-by-user",
        details: "Der laufende Engineering-Agent und zugehoerige Workloads wurden abgebrochen.",
      }).catch(() => undefined);
      setStatusError("Auftrag abgebrochen.");
    } catch (error) {
      setStatusError(error instanceof Error ? error.message : "Der Auftrag konnte nicht abgebrochen werden.");
    } finally {
      setCancelBusy(false);
    }
  }

  function selectedFor(group: ChoiceGroup) {
    if (group.id === "technologies") return selectedTechnologies;
    return [];
  }

  function activeGroupForStep() {
    if (phase === "status") return null;
    const id = questionnaireSteps[step]?.id;
    if (id === "technologies") return technologyGroup;
    return null;
  }

  async function answerInlineQuestion(answer: AgentInput) {
    if (!currentQuestion || currentQuestion.id === answeredQuestionKey || agentPending || !runId) return;
    if (!('question_id' in answer) || answer.question_id !== currentQuestion.id) return;
    await writeWizardDiagnostic("question", {
      projectId,
      runId,
      step: workflow?.steps.find((item) => WORKFLOW_PROGRESS_BY_STATUS[item.status] < 100)?.id ?? "agent",
      event: "question-answered",
      details: { question_id: currentQuestion.id, answer },
    }).catch((error) => {
      setStatusError(error instanceof Error ? error.message : "Antwortprotokoll konnte nicht geschrieben werden.");
    });
    try {
      if (!await sendWizardOperation('CONTINUE', answer.type === 'SKIP_QUESTION' ? 'Rückfrage überspringen.' : 'Auswahl zur Agentenrückfrage übernehmen.', answer)) return;
      const conversation = await readConversation(projectId, undefined, undefined, { fresh: true });
      setWizardConversation(conversation.data);
      if (conversation.data.questions[answer.question_id]?.status !== 'OPEN') setAnsweredQuestionKey(answer.question_id);
    } catch (error) {
      const rawMessage = error instanceof Error ? error.message : "Die Antwort konnte nicht an den Popup-Agenten gesendet werden.";
      setStatusError(agentErrorText(rawMessage));
      setAnsweredQuestionKey("");
      await writeWizardDiagnostic("error", {
        projectId,
        runId,
        step: "popup-agent",
        event: "popup-answer-failed",
        details: rawMessage,
      }).catch(() => undefined);
    }
  }

  async function approveWarningsAndContinue() {
    if (!preflightWarningSnapshot || preflightWarningBusy || !runId) return;
    setPreflightWarningBusy(true);
    setStatusError("");
    try {
      const result = await approvePreflightWarnings(preflightWarningSnapshot.id, "engineering-wizard-user");
      if (!result.preflight.ready_for_simulation) throw new Error("Der Warnungsstand hat sich geändert. Bitte den Preflight erneut prüfen.");
      setPreflightWarningSnapshot(null);
      await retryPopupRun(false, "review");
    } catch (error) {
      setStatusError(error instanceof Error ? error.message : String(error));
    } finally {
      setPreflightWarningBusy(false);
    }
  }

  async function retryPopupRun(automatic = false, reason: "recovery" | "review" = "recovery") {
    if (agentPending || !runId) return;
    setStatusError("");
    try {
      const savedWizard = workflow?.context.agent_wizard_status as Record<string, unknown> | undefined;
      if (savedWizard?.run_id !== runId && submittedContext?.agent_prompt) {
        const target = [...wizardTargets].reverse().find(id => submittedContext.scope_ids.includes(id)) ?? 'engineering_model';
        await sendWizardOperation('START', submittedContext.agent_prompt, undefined, { runId, context: submittedContext, target });
        return;
      }
      await writeWizardDiagnostic("workflow", {
        projectId,
        runId,
        step: "agent-start",
        event: reason === "review" ? "popup-agent-review-continued" : automatic ? "popup-agent-auto-recovered" : "popup-agent-resumed",
        details: 'Fortsetzung des gespeicherten Auftrags mit seiner aktuellen Revision und seinem bestätigten Ziel.',
      }).catch(() => undefined);
      await sendWizardOperation('CONTINUE', reason === 'review' ? 'Nach der Freigabe fortfahren.' : 'Gespeicherten Auftrag fortsetzen.', { type: 'RESUME' }, undefined, automatic && reason === 'recovery');
    } catch (error) {
      const rawMessage = error instanceof Error ? error.message : "Der Popup-Agent konnte nicht erneut gestartet werden.";
      setStatusError(agentErrorText(rawMessage));
      await writeWizardDiagnostic("error", {
        projectId,
        runId,
        step: "popup-agent",
        event: "popup-agent-restart-failed",
        details: rawMessage,
      }).catch(() => undefined);
    }
  }

  async function approveRoutingAndContinue() {
    const approval = routingApprovalProgress(routingEntries);
    const routeIds = approval.routes
      .filter((route) => route.validation?.valid === true && String(route.approval_state).toUpperCase() !== "APPROVED")
      .map((route) => route.id);
    if (!routeIds.length || routingReviewBusy || agentPending || !runId) return;
    setRoutingReviewBusy(true);
    setStatusError("");
    try {
      await approveRoutes(routeIds, projectId);
      const [nextWorkflow, nextRoutes] = await Promise.all([getWorkflowSummary(projectId, { fresh: true }), listRoutes(projectId)]);
      setWorkflow(nextWorkflow);
      setRoutingEntries(nextRoutes);
      await writeWizardDiagnostic("question", {
        projectId,
        runId,
        step: "routing",
        event: "routing-review-approved",
        details: { approved_routes: routeIds.length },
      });

      const workflowTarget = [...(submittedContext?.scope_ids ?? [])]
        .reverse()
        .find((stepId) => SCOPE_GROUP.options.some((option) => option.id === stepId)) as WorkflowStepId | undefined;
      if (workflowTarget && workflowTarget !== "routing") {
        await sendWizardOperation('CONTINUE', `${routeIds.length} Routing-Einträge freigegeben. Auftrag fortsetzen.`, { type: 'RESUME' });
      }
    } catch (error) {
      const rawMessage = error instanceof Error ? error.message : "Das Routing-Review konnte nicht abgeschlossen werden.";
      setStatusError(agentErrorText(rawMessage));
      await writeWizardDiagnostic("error", {
        projectId,
        runId,
        step: "routing",
        event: "routing-review-failed",
        details: rawMessage,
      }).catch(() => undefined);
    } finally {
      setRoutingReviewBusy(false);
    }
  }

  async function submitSupplement() {
    const addition = supplementText.trim();
    if (!addition || supplementBusy || agentPending || !runId) return;
    setSupplementBusy(true);
    setStatusError("");
    try {
      await writeWizardDiagnostic("question", {
        projectId,
        runId,
        step: workflow?.active_step ?? "engineering_model",
        event: "analysis-supplement-submitted",
        details: addition,
      });
      if (!await sendWizardOperation('AMEND', addition)) return;
      setSupplementText("");
      setSupplementOpen(false);
    } catch (error) {
      const rawMessage = error instanceof Error ? error.message : "Die Ergänzung konnte nicht verarbeitet werden.";
      setStatusError(agentErrorText(rawMessage));
      await writeWizardDiagnostic("error", {
        projectId,
        runId,
        step: workflow?.active_step ?? "engineering_model",
        event: "analysis-supplement-failed",
        details: rawMessage,
      }).catch(() => undefined);
    } finally {
      setSupplementBusy(false);
    }
  }

  async function adoptLinkedDraftRevision() {
    if (supplementBusy || agentPending || !runId || !submittedContext || !linkedDraftStatus?.ready) return;
    setSupplementBusy(true); setStatusError('');
    try {
      if (readActiveProjectId() !== projectId) throw new Error('Das aktive Projekt wurde gewechselt.');
      const response = await fetch('/api/engineering/agent/project-draft/workflow-request', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-ID': projectId },
        body: JSON.stringify({ draft_id: linkedDraftStatus.draftId, revision: linkedDraftStatus.revision,
          run_id: runId, project_name: submittedContext.project_name, scope_ids: submittedContext.scope_ids }),
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.findings?.[0]?.message ?? 'Entwurf benötigt weitere Angaben.');
      if (readActiveProjectId() !== projectId) throw new Error('Das aktive Projekt wurde gewechselt.');
      const nextContext = result.data.context as AgentWizardContext;
      const target = wizardTargets.find(value => value === result.data.target);
      if (nextContext.project_id !== projectId || nextContext.run_id !== runId || !target) throw new Error('Ungültiger aktualisierter Auftrag.');
      if (!await sendWizardOperation('AMEND', result.data.prompt, undefined, { runId, context: nextContext, target })) return;
      setSubmittedContext(nextContext); setReviewProposal(null); setSupplementOpen(false);
    } catch (error) {
      setStatusError(agentErrorText(error instanceof Error ? error.message : 'Entwurfsrevision konnte nicht übernommen werden.'));
    } finally { setSupplementBusy(false); }
  }

  const activeGroup = activeGroupForStep();
  const activeStepId = visibleSteps[step]?.id ?? "status";
  const clusterLocationByDevice = new Map<string, string>();
  for (const assignment of equipmentClusterAssignments) {
    for (const controller of assignment.tree ?? []) {
      clusterLocationByDevice.set(controller.name, assignment.cluster_id);
      for (const leaf of [...controller.sensors, ...controller.actuators]) clusterLocationByDevice.set(leaf.name, assignment.cluster_id);
    }
    for (const leaf of assignment.unassigned ?? []) clusterLocationByDevice.set(leaf.name, assignment.cluster_id);
  }
  const openDeviceNames = [...new Set([
    ...unresolvedSensorMeasurements.map((row) => row.name),
    ...unresolvedCommands,
    ...unresolvedConnections.map((chain) => chain.hardware_name),
  ])];
  const connectionProposals = unresolvedConnections.flatMap(chain => {
    const proposal = proposedDeviceConnection(chain.hardware_name, selectedDeviceConnectionTypes);
    return proposal ? [{ name: chain.hardware_name, ...proposal }] : [];
  });
  const commandProposals = unresolvedCommands.flatMap(name => {
    const proposal = proposedActuatorCommand(name, deviceRowByName.get(name)?.chain?.hardware_description ?? '');
    return proposal ? [{ name, ...proposal }] : [];
  });
  const acceptDeviceProposals = () => {
    setTaskText(current => {
      let next = current;
      for (const proposal of connectionProposals)
        next = selectDeviceConnectionInTask(next, proposal.name, proposal.technology);
      for (const proposal of commandProposals)
        next = selectActuatorCommand(next, proposal.name, proposal.choice, next);
      return selectSensorMeasurements(next, resolvedSensorMeasurements);
    });
  };
  const unclusteredDeviceRows = deviceRows.filter((row) => !clusterLocationByDevice.has(row.name));
  const renderDeviceControls = (name: string) => {
    const row = deviceRowByName.get(name);
    if (!row) return null;
    const { chain, sensor, measurementLabel } = row;
    const templateCommandHint = /Schaltausgang/i.test(name)
      ? 'Generischer binärer Schaltausgang (0/1). Welches Bauteil er schaltet, ist nicht angegeben.'
      : /Stellglied/i.test(name)
        ? 'Generisches Stellglied (0–100 %). Die physische Wirkung ist nicht angegeben.'
        : 'Simulationsannahme; Wirkung und Kodierung des Ausgangs sind fachlich zu prüfen.';
    return <div className="agent-device-controls">
      {sensor && <label className="agent-device-choice"><span>Messgröße</span><select aria-label={measurementLabel} disabled={effectiveBusy} value={resolvedSensorMeasurements[name] ?? ''} onChange={event => setTaskText(selectSensorMeasurement(taskText, name, event.target.value))}>
        <option value="" disabled>Bitte auswählen</option>
        {SENSOR_MEASUREMENTS.map(item => <option key={item.id} value={item.id}>{item.label} ({item.unit})</option>)}
      </select></label>}
      {chain?.device_type === 'ActuatorController' && <label className="agent-device-choice"><span>Stellbefehl</span><select aria-label={`${name}: Stellbefehl`} disabled={effectiveBusy}
        value={actuatorCommandChoice(selectedActuatorCommands[name]) || (unresolvedCommands.includes(name) ? '' : 'TEMPLATE')}
        onChange={event => {
          setTaskText(selectActuatorCommand(taskText, name, event.target.value, commandSource));
          setNotes(notes.replace(/\n?^- (?:Weitere Hinweise:\s*-\s*)?Aktor-Befehle:[^\r\n]*$/gm, '').trim());
        }}>
        <option value="" disabled>Bitte auswählen</option>
        <option value="ON_OFF">Ein/Aus: 0 = aus, 1 = ein (1 Bit)</option>
        <option value="OPEN_CLOSE">Auf/Zu: 0 = zu, 1 = auf (1 Bit)</option>
        <option value="POSITION">Stellposition: 0–100 %, 0,1 % (10 Bit)</option>
        <option value="CUSTOM" disabled>Eigene Kodierung aus dem Auftrag</option>
        <option value="TEMPLATE" disabled>Generischer Ausgang aus der Simulationsvorlage</option>
      </select>{!unresolvedCommands.includes(name) && !actuatorCommandChoice(selectedActuatorCommands[name]) && <small>{templateCommandHint}</small>}</label>}
      <label className="agent-device-choice"><span>Verbindungstyp</span><select aria-label={`${name}: Anschluss`} disabled={effectiveBusy || (sensor && !chain)} value={!chain || chain.interface_type === 'Other' ? '' : chain.interface_type} onChange={event => selectDeviceConnection(name, event.target.value)}>
        <option value="">Bitte auswählen</option>
        {[...new Set(['I2C', 'SPI', 'UART', 'ModbusRTU', 'ModbusTCP', 'IO_LINK', 'GPIO', 'PWM', 'ADC', 'DAC', ...selectedDeviceConnectionTypes, ...(chain?.interface_type && chain.interface_type !== 'Other' ? [chain.interface_type] : [])])].map(technology => <option key={technology} value={technology}>{technology}</option>)}
      </select></label>
    </div>;
  };
  const startBlockers = [
    ...(pendingTaskFiles.length ? [{ step: 'project', text: 'Die ausgewählten Dateien zuerst einlesen oder die Auswahl entfernen.' }] : []),
    ...(plannedEquipment.unresolvedCommunication ?? []).map(text => ({ step: 'equipment', text })),
    ...(plannedEquipment.documentReviewRequired ? [{ step: 'project', text: 'Die angegebene Quelle vollständig auswerten und die erkannten Geräte und Funktionen prüfen und übernehmen.' }] : []),
    ...(referenceExample && !acceptedReference ? [{ step: 'project', text: 'Die aktuellen Referenzannahmen vollständig prüfen und übernehmen.' }] : []),
    ...(unresolvedDocumentFunctions.length ? [{ step: 'equipment', text: `Ausführenden Controller für ${unresolvedDocumentFunctions.length} Funktionsbefunde festlegen und übernehmen.` }] : []),
    ...(!projectReady ? [{ step: 'project', text: 'Bitte einen Projektnamen eingeben.' }] : []),
    ...(!taskReady ? [{ step: 'project', text: 'Bitte die Projektbeschreibung ergänzen.' }] : []),
    ...(!architectureReady ? [{ step: 'architecture', text: 'Bitte die Architektur auswählen und vervollständigen.' }] : []),
    ...(!equipmentReady ? [{ step: 'equipment', text: intakeRequirement && equipmentValues.actuators === ''
      ? 'Die Anzahl der Ventile bzw. Aktoren ist noch offen.' : 'Die verbindlichen Geräteanzahlen fehlen oder sind ungültig.' }] : []),
    ...(!acceptedReference && !equipmentOwnershipReady ? [{ step: 'equipment', text: 'Die Zuordnung der Teilnehmer zu ihren Controllern ist noch offen.' }] : []),
    ...(!plannedEquipment.documentReviewRequired && !equipmentIdentityReady ? [{ step: 'equipment', text: plannedEquipment.sourcePlanningRequired
      ? 'Den aus der Quelle ausgearbeiteten Geräteplan prüfen und übernehmen, damit konkrete Geräte und Systemcluster verfügbar werden.'
      : 'Geräteanzahl und konkret benannte Geräte stimmen noch nicht überein. Bitte Geräte in der Anforderung benennen; fehlende Geräte werden nicht erfunden.' }] : []),
    ...(!acceptedReference && unresolvedConnections.length ? [{ step: 'equipment', text: `Anschlüsse festlegen: ${unresolvedConnections.map(chain => chain.hardware_name).join(', ')}. Eine Auswahl für den Controller ersetzt nicht die Anschlüsse seiner Sensoren und Aktoren.` }] : []),
    ...(!acceptedReference && unresolvedSensorMeasurements.length ? [{ step: 'equipment', text: `Messgrößen festlegen: ${unresolvedSensorMeasurements.map(row => row.name).join(', ')}.` }] : []),
    ...(!acceptedReference && unresolvedCommands.length ? [{ step: 'equipment', text: `Stellbefehl und Kodierung festlegen: ${unresolvedCommands.join(', ')}.` }] : []),
    ...(!acceptedReference && !equipmentClusterValidationReady ? [{ step: 'equipment', text: 'Die markierten Cluster benötigen eine zulässige Buswahl.' }] : []),
    ...(!communicationSystemReady ? [{ step: 'equipment', text: 'Bitte die Anzahl der Kommunikationssysteme korrigieren.' }] : []),
    ...(domainMismatch && !domainMismatchAccepted ? [{ step: 'equipment', text: 'Industrieangabe und Geräte passen noch nicht zusammen.' }] : []),
  ];
  const primaryDisabled = (activeStepId === 'status' ? effectiveBusy : questionnaireNavigationBusy)
    || (phase === 'questionnaire' && !catalogLoaded)
    || (activeStepId === 'status' && startBlockers.length > 0)
    || (activeStepId === "project" && (!projectReady || !taskReady))
    || (activeStepId === "architecture" && !architectureReady);
  const readinessDiagnosticSignature = JSON.stringify({
    phase, step: activeStepId, blockers: startBlockers,
    busyReasons: [busy && 'agent', submitting && 'submitting', documentIntakeBusy && 'document-intake',
      referenceBusy && 'reference', readingTaskAttachments && 'attachments', !wizardPreferencesReady && 'preferences',
      Boolean(wizardRestoreError) && 'restore-error'].filter((reason): reason is string => Boolean(reason)),
    documentReviewed: Boolean(activeDocumentEquipment), referenceAccepted: Boolean(acceptedReference),
    requested: equipmentCounts, identified: identifiedCounts,
  });
  const lastReadinessDiagnosticRef = useRef('');
  useEffect(() => {
    if (!wizardPreferencesReady || !taskReady || readActiveProjectId() !== projectId) return;
    const identity = JSON.stringify([projectId, runId, documentSourceIdentity, readinessDiagnosticSignature]);
    if (identity === lastReadinessDiagnosticRef.current) return;
    let active = true;
    // Record settled transitions rather than one network write for every keystroke/render.
    const timer = window.setTimeout(() => {
      void wizardSourceFingerprint(documentSourceIdentity).then(sourceSha256 => {
        if (!active || readActiveProjectId() !== projectId) return;
        lastReadinessDiagnosticRef.current = identity;
        traceWizardDiagnostic('workflow', { projectId, runId: runId || 'none', step: activeStepId,
          event: 'wizard-readiness-changed', details: wizardReadinessDiagnostic({
            ...JSON.parse(readinessDiagnosticSignature), sourceSha256, sourceCharacters: documentSourceIdentity.length,
          }) });
      }).catch(() => {
        if (active) traceWizardDiagnostic('error', { projectId, runId: runId || 'none', step: activeStepId,
          event: 'wizard-readiness-unavailable', details: { reason: 'source-fingerprint-unavailable' } });
      });
    }, 350);
    return () => { active = false; window.clearTimeout(timer); };
  }, [projectId, documentSourceIdentity, readinessDiagnosticSignature, wizardPreferencesReady, taskReady, runId, activeStepId]);
  const visibleQuestion = currentQuestion?.id === answeredQuestionKey ? null : currentQuestion;
  const persistedStatusRows = SCOPE_GROUP.options.map((option, index) => {
    const workflowStepId = option.id as WorkflowStepId;
    const workflowStep = workflow?.steps.find((item) => item.id === workflowStepId);
    const revisedModelPending = workflowStepId === 'engineering_model' && execution?.model_review_required === true;
    const artifactComplete = !revisedModelPending && ["COMPLETE", "APPROVED", "WARNING"].includes(workflowStep?.status ?? "EMPTY");
    const blocked = !artifactComplete && execution?.step === workflowStepId && execution.state === "BLOCKED";
    const staleRunning = !artifactComplete && execution?.step === workflowStepId && execution.state === "RUNNING" && executionStopped;
    const building = !artifactComplete && execution?.step === workflowStepId && (execution.state === "RUNNING" || blocked);
    const awaitingReview = !artifactComplete && agentReviewStep(execution) === workflowStepId;
    const workflowStatus: WorkflowStatus = staleRunning
      ? "ERROR"
      : revisedModelPending ? 'IN_PROGRESS' : workflowStep?.status ?? "EMPTY";
    const displayStatus: WorkflowDisplayStatus = blocked ? "BLOCKED" : awaitingReview ? "REVIEW_REQUIRED" : workflowStatus;
    return {
      displayStatus,
      id: workflowStepId,
      label: option.label.replace(/^\d+\s+/, ""),
      position: index + 1,
      progress: building
        ? Math.min(99, agentBuildProgressPercent(execution))
        : awaitingReview ? 99 : wizardStepProgress(workflowStatus),
      selected: submittedContext?.scope_ids.includes(workflowStepId) ?? scope.includes(workflowStepId),
      status: workflowStatus,
    };
  });
  const activeStatusIndex = agentPending
    ? persistedStatusRows.findIndex((item) => parametersWorking ? item.id === "parameters"
      : execution?.state === "RUNNING" ? item.id === execution.step : item.selected && item.progress < 100)
    : -1;
  const statusRows = persistedStatusRows.map((item, index) => {
    const active = index === activeStatusIndex;
    const workflowProgress = active && execution?.state !== "RUNNING" ? Math.max(15, item.progress) : item.progress;
    return {
      ...item,
      active,
      progress: item.id === "parameters" ? parameterProgress : workflowProgress,
    };
  });
  const overallProgress = Math.round(statusRows.reduce((sum, item) => sum + item.progress, 0) / statusRows.length);
  const workflowHasProgress = persistedStatusRows.some((item) => item.progress > 0);
  const currentStatusStep = statusRows.find((item) => item.active || (executionStopped && item.id === execution?.step))?.label
    ?? persistedStatusRows.find((item) => item.selected && !["COMPLETE", "APPROVED", "WARNING"].includes(item.status))?.label ?? "Abgeschlossen";
  const activeAnalysis = performance?.ai?.provider
    ? performance.ai.provider === "hybrid-demand"
      ? "Regelwerk + KI bei Bedarf"
      : performance.ai.provider
    : "Regelwerk";
  const activeModel = performance?.ai
    ? performance.ai.local_model_loaded
      ? performance.ai.local_model
      : `Standby: ${performance.ai.local_model}`
    : performance?.ollama[0]?.name ?? "Standby";
  const hasResumablePrompt = currentRunMessages.some((message) => (
    message.role === "user" && textFromParts(message.parts).includes(`- Lauf-ID: ${runId}`)
  )) || Boolean(submittedContext?.agent_prompt?.trim());
  const routingReview = routingApprovalProgress(routingEntries);
  const appliedReviewAwaitingState = execution?.state === "REVIEW_REQUIRED" && reviewProposal?.status === 'APPLIED';
  const automaticContinuationPending = execution?.state === 'READY_TO_CONTINUE' || appliedReviewAwaitingState;
  const modelReviewPending = !agentPending && !appliedReviewAwaitingState && agentReviewStep(execution) === "engineering_model"
    && (execution?.model_review_required || !["COMPLETE", "APPROVED", "WARNING"].includes(workflow?.statuses.engineering_model ?? "EMPTY"));
  const routingReviewPending = !agentPending && !appliedReviewAwaitingState
    && !executionStopped && !routingReview.complete
    && !modelReviewPending && (routingReview.total > 0 || agentReviewStep(execution) === "routing");
  const workflowReviewPending = !agentPending && !appliedReviewAwaitingState && execution?.state === "REVIEW_REQUIRED";
  const runPaused = !agentPending && !automaticContinuationPending && !workflowReviewPending && !routingReviewPending && !modelReviewPending
    && (executionStopped || persistedStatusRows.some((item) => item.selected && !["COMPLETE", "APPROVED", "WARNING"].includes(item.status)));
  const canRetryPopupRun = !execution?.blocking_findings?.length && wizardRunCanRetry(runPaused, hasResumablePrompt, execution);
  const needsAutomaticRecovery = wizardRunNeedsAutomaticRecovery({
    runPaused,
    hasResumablePrompt,
    run: execution,
    automaticResumeCount,
    restoredSession: submittedAt === 0,
  });
  useEffect(() => {
    const recoveryKey = `${runId}:${execution?.updated_at ?? 'restored'}`;
    if (resumePassive || !needsAutomaticRecovery || !runId || automaticRecoveryRef.current === recoveryKey) return;
    automaticRecoveryRef.current = recoveryKey;
    void retryPopupRun(true);
  }, [needsAutomaticRecovery, runId, execution?.updated_at, resumePassive]);
  useEffect(() => {
    const key = execution?.state === "READY_TO_CONTINUE"
      ? `${execution.run_id}:${execution.step}:${execution.updated_at}`
      : "";
    if (resumePassive || !key || agentPending || !hasResumablePrompt || readyContinuationRef.current === key) return;
    readyContinuationRef.current = key;
    void retryPopupRun(true, "review");
  }, [agentPending, execution?.run_id, execution?.state, execution?.step, execution?.updated_at, hasResumablePrompt, resumePassive]);
  const lastAssistantText = [...currentRunMessages].reverse()
    .find((message) => message.role === "assistant" && textFromParts(message.parts).trim());
  const runMessage = execution?.state === "RUNNING" && executionStopped
    ? `Seit mehr als zwei Minuten liegt kein Laufstatus vor. Letzter Stand: ${execution.message}`
    : execution?.message || (lastAssistantText ? textFromParts(lastAssistantText.parts) : "");
  const preflightWarningsPending = runPaused && runMessage.includes("READY_WITH_WARNINGS");
  useEffect(() => {
    if (!preflightWarningsPending) { setPreflightWarningSnapshot(null); return; }
    let cancelled = false;
    void getPreflightSnapshot().then(snapshot => {
      if (!cancelled) setPreflightWarningSnapshot(snapshot);
    }).catch(error => {
      if (!cancelled) setStatusError(error instanceof Error ? error.message : String(error));
    });
    return () => { cancelled = true; };
  }, [preflightWarningsPending, projectId, runId]);
  const approvableRoutingCount = routingReview.routes.filter(
    (route) => route.validation?.valid === true && String(route.approval_state).toUpperCase() !== "APPROVED",
  ).length;
  const engineeringCounts = workflow?.artifact_checks?.engineering_model?.counts ?? {};
  const proposalChanges = reviewProposal?.changes ?? [];
  const proposalCount = (objectType: string) => proposalChanges.filter((change) => change.object_type === objectType).length;
  const proposedRoutingCount = proposalCount("RoutingEntry");
  const displayedRoutingTotal = routingReview.total || proposedRoutingCount;
  const displayedRoutingValid = routingReview.total > 0 ? approvableRoutingCount
    : proposedRoutingCount > 0 ? reviewProposal?.validation_result.valid_count
      ?? (["VALIDATED", "APPROVED", "APPLIED"].includes(String(reviewProposal?.status)) ? proposedRoutingCount : 0) : 0;
  const submittedEquipment = useMemo(() => submittedContext?.agent_prompt
    ? extractEngineeringSpecification(
        submittedContext.agent_prompt,
        submittedContext.hardware_counts ?? {},
        submittedContext.model_type,
      )
    : null, [submittedContext]);
  const hardwareRevision = workflow?.versions?.engineering_model;
  useEffect(() => {
    if (phase !== "status") return;
    let active = true;
    void listAllEngineeringObjects("hardware-nodes", projectId).then((items) => {
      if (active) setHardwareItems(items);
    }).catch(() => undefined);
    return () => { active = false; };
  }, [phase, hardwareRevision]);
  const hardwareByType = workflow?.artifact_checks?.engineering_model?.hardware_by_type ?? {};
  const hardwareNodes = Array.isArray(workflow?.topology?.nodes) ? workflow.topology.nodes : [];
  const proposalHardware = proposalChanges
    .filter((change) => change.object_type === "HardwareNode")
    .map((change, index) => ({
      id: change.local_ref ?? `proposal-hardware-${index}`,
      name: String(change.data?.name ?? change.object_name ?? change.local_ref ?? "HardwareNode"),
      device_type: String(change.data?.device_type ?? ""),
    }));
  const controllerCount = Object.entries(hardwareByType)
    .filter(([deviceType]) => isEngineeringControllerDevice(deviceType))
    .reduce((total, [, count]) => total + Number(count), 0);
  const hardwareDetails = {
    ecus: controllerCount || hardwareNodes.filter((node) => String(node.kind).toLowerCase() === "ecu").length || proposalHardware.filter((item) => isEngineeringControllerDevice(item.device_type)).length || submittedEquipment?.targetCounts.ecus || 0,
    gateways: Number(hardwareByType.Gateway ?? hardwareNodes.filter((node) => String(node.kind).toLowerCase() === "gateway").length) || proposalHardware.filter((item) => item.device_type === "Gateway").length || submittedEquipment?.targetCounts.gateways || 0,
    sensors: Number(hardwareByType.SensorController ?? hardwareNodes.filter((node) => String(node.kind).toLowerCase() === "sensor").length) || proposalHardware.filter((item) => item.device_type === "SensorController").length || submittedEquipment?.targetCounts.sensors || 0,
    actuators: Number(hardwareByType.ActuatorController ?? hardwareNodes.filter((node) => String(node.kind).toLowerCase() === "actuator").length) || proposalHardware.filter((item) => item.device_type === "ActuatorController").length || submittedEquipment?.targetCounts.actuators || 0,
  };
  const displayedHardwareItems = hardwareItems.length > 0
    ? hardwareItems.map((item) => ({
        id: item.id,
        name: String(item.name),
        device_type: "device_type" in item ? String(item.device_type) : "",
      }))
    : proposalHardware.length > 0 ? proposalHardware : (submittedEquipment?.chains ?? []).map((item, index) => ({
        id: `proposal-${item.device_type}-${item.hardware_name}-${index}`,
        name: item.hardware_name,
        device_type: item.device_type,
      }));
  const displayedPlannedNetworkConnections = submittedContext?.planned_network_connections ?? plannedNetworkConnectionCount({
    architectureId: submittedContext?.network_architecture?.id ?? selectedArchitecture?.id,
    participantLimits: normalizeEngineeringWizardSettings(workflow?.context.engineering_wizard_settings).bus_participant_limits,
    clusterAssignments: submittedContext?.system_cluster_assignments ?? equipmentClusterAssignments,
    equipmentCounts: hardwareDetails,
  });
  const blockerDetails = workflow?.active_step === "engineering_model"
    ? scopeMismatchSummaries(workflow.artifact_checks?.engineering_model?.scope_mismatches)
    : [];
  const blockerSummary = blockerDetails.join(" · ");
  const documentedDeviationSummary = documentedScopeDeviationSummary(workflow?.context?.agent_wizard_status);
  const blockedTitle = blockerSummary
    ? `Auftrag angehalten: ${blockerSummary}`
    : documentedDeviationSummary ? `Dokumentierte Abweichung: ${documentedDeviationSummary}` : "Auftrag angehalten";
  const analysisCounts = [
    ...EQUIPMENT_CATEGORIES.map(({ key, label }) => ({
      label,
      value: hardwareDetails[key],
      detail: `${hardwareDetails[key]} erkannte Hardware-Teilnehmer. Die Device Class entscheidet, ob daraus eine eigene Funktion wird.`,
    })),
    {
      label: "Funktionen",
      value: Number(engineeringCounts.functions ?? proposalCount("Function")),
      detail: "Soll nach Class-Modell nur fuer Class 3/4 automatisch entstehen. Basic/Passive Sensoren und Aktoren bleiben ohne kuenstliche Function.",
    },
    {
      label: "Interfaces",
      value: Number(engineeringCounts.interfaces ?? proposalCount("Interface")),
      detail: "Logische Interfaces werden je Teilnehmer oder Subsystem erzeugt. Direkte Hardware-Interfaces zaehlen separat im Hardware-Interface-Modell.",
    },
    {
      label: "Nachrichten",
      value: Number(engineeringCounts.messages ?? proposalCount("Message")),
      detail: "Gepackte Kommunikationsobjekte. Mehrere Signale koennen eine Nachricht teilen, wenn Bus, Zyklus und Producer passen.",
    },
    {
      label: "Signale",
      value: Number(engineeringCounts.signals ?? proposalCount("Signal")),
      detail: "Einzelne Werte, Statuscodes, Commands oder Datenindikatoren innerhalb der Nachrichten.",
    },
    {
      label: "Netzverbindungen",
      value: displayedPlannedNetworkConnections,
      detail: "Geplante physische oder logische Netzpfade aus Architektur, Clustern und Teilnehmerumfang.",
    },
    {
      label: "Routen",
      value: displayedRoutingTotal,
      detail: "Vorbereitete Routing-Pfade, die vor der Uebernahme validiert und freigegeben werden muessen.",
    },
  ];
  const analysisHeading = wizardAnalysisHeading({
    agentPending,
    currentStep: currentStatusStep,
    executionState: execution?.state,
    modelReviewPending,
    routingReviewPending,
    runPaused,
  });

  if (!wizardPreferencesReady || wizardRestoreError) return <section className="eng-agent-questionnaire" aria-label="Gespeicherten Auftrag wiederherstellen">
    {wizardRestoreError ? <><p role="alert">{wizardRestoreError} Der gespeicherte Auftrag bleibt erhalten.</p>
      <button type="button" onClick={() => setWizardRestoreRevision(value => value + 1)}>Auftrag erneut laden</button></>
      : <p role="status">Gespeicherter Auftrag und Bestätigungsschritt werden wiederhergestellt …</p>}
  </section>;

  if (linkedDraftId && phase === 'questionnaire') return <section className="eng-agent-questionnaire" aria-label="Geführte Agent-Rückfrage">
    <h3>Gespeicherten Projektentwurf ausführen</h3>
    <p>Chat und Wizard verwenden denselben Entwurf. Speichere die Angaben, bevor du den gewünschten Workflow startest.</p>
    <label>Projektname<input value={projectName} maxLength={120} disabled={effectiveBusy} onChange={event => changeProjectName(event.target.value)} /></label>
    <ProjectDraftEditor projectId={projectId} draftId={linkedDraftId} onStateChange={setLinkedDraftStatus} />
    <fieldset disabled={effectiveBusy}><legend>Workflowumfang</legend>
      {SCOPE_GROUP.options.map(option => <label key={option.id}><input type="checkbox" checked={scope.includes(option.id)}
        onChange={() => setScope(current => current.includes(option.id) ? current.filter(id => id !== option.id) : [...current, option.id])} />{option.label}</label>)}
    </fieldset>
    {statusError && <p role="alert">{statusError}</p>}
    {catalogError && <p role="alert">{catalogError} <button type="button" onClick={() => setCatalogReload(value => value + 1)}>Technologiekatalog erneut laden</button></p>}
    <button type="button" className="button primary" disabled={effectiveBusy || !catalogLoaded || !linkedDraftStatus?.ready || !projectName.trim() || !scope.length}
      onClick={() => void submitLinkedDraft()}>{submitting ? 'Wird übernommen …' : 'Auftrag starten'}</button>
  </section>;

  return (
    <section className="eng-agent-questionnaire" aria-label="Geführte Agent-Rückfrage">
      {phase === 'questionnaire' && <p role="status">{pendingTaskFiles.length ? 'Dateiauswahl noch nicht eingelesen und nicht gespeichert.' : draftSaveState === 'saved' ? 'Entwurf im Projekt gesichert.'
        : draftSaveState === 'saving' ? 'Entwurf wird im Projekt gespeichert …' : ''}</p>}
      {draftStorageError && phase === 'questionnaire' && <p role="alert">{draftStorageError}
        <button type="button" onClick={() => void flushIntake().catch(() => undefined)}>Speichern erneut versuchen</button></p>}
      {resumePassive && <p role="status">{restoredSourceEditIsCurrent
        ? documentAnalysisRequired
          ? 'Die Ausführung bleibt pausiert. Die geänderte Quelle kann ausdrücklich erneut geprüft werden.'
          : 'Die Ausführung bleibt pausiert. Die geänderte Eingabe startet keine Ausführung.'
        : 'Gespeicherten Wizard wiederhergestellt. Es wurde keine neue Auswertung gestartet.'}
        <button type="button" disabled={effectiveBusy} onClick={() => setResumePassive(false)}>Auswertung fortsetzen</button></p>}
      {localRecoveryAvailable && phase === 'questionnaire' && <details><summary>Abweichende lokale Sicherung vorhanden</summary>
        <p>Der Projektstand wurde geladen. Eine abweichende Eingabe aus diesem Browser wurde nicht überschrieben.</p>
        <button type="button" disabled={effectiveBusy} onClick={() => {
          localRecoverySelectionRef.current = intakeStore.recovery; setWizardRestoreRevision(value => value + 1);
        }}>Lokale Eingabe wiederherstellen</button></details>}
      <div className="eng-agent-questionnaire-head">
        <div>
          <strong>{title}</strong>
          <span>{visibleSteps[step]?.label}: Schritt {step + 1} von {visibleSteps.length}</span>
        </div>
        {phase === "status" ? (
          <span className={`agent-wizard-live ${displayedStatusError || runPaused ? "error" : ""}`}><i aria-hidden="true" /> {displayedStatusError ? "Diagnosehinweis" : agentPending ? "Agent arbeitet" : runPaused ? "Angehalten" : workflowReviewPending || routingReviewPending ? "Freigabe erforderlich" : "Live"}</span>
        ) : (
          <button className="button primary tiny" disabled={primaryDisabled} onClick={handlePrimary} type="button">
            {submitting ? "Wird übernommen ..." : activeStepId === 'status' ? 'Auftrag starten' : "Weiter"}
          </button>
        )}
      </div>
      <div className="agent-questionnaire-steps" aria-label="Rückfrage-Schritte">
        {visibleSteps.map((item, index) => (
          <button
            className={index === step ? "active" : ""}
            disabled={
              questionnaireNavigationBusy
              || (phase === "status" && (!canReturnToQuestionnaire || item.id === "status"))
              || (item.id !== 'status' && index > 0 && !projectReady)
              || (item.id === "equipment" && !taskReady)
              || (item.id !== 'status' && index > architectureStepIndex && !architectureReady)
            }
            key={item.id}
            title={item.label}
            onClick={() => void navigateQuestionnaireStep(index)}
            type="button"
          >
            {index + 1}
          </button>
        ))}
      </div>
      {phase === 'questionnaire' && (catalogError
        ? <p role="alert">{catalogError} <button type="button" onClick={() => setCatalogReload(value => value + 1)}>Technologiekatalog erneut laden</button></p>
        : !catalogLoaded && <p role="status">Vollständiger Technologiekatalog wird geladen …</p>)}
      {activeStepId === "project" && (
        <fieldset className="agent-choice-group agent-project-name-step">
          <legend>Projekt benennen</legend>
          <label htmlFor="engineering-project-name">
            <span>Projektname</span>
            <input
              autoFocus
              disabled={effectiveBusy}
              id="engineering-project-name"
              maxLength={120}
              onChange={(event) => changeProjectName(event.target.value)}
              placeholder="z. B. NIS Restbussimulation"
              value={projectName}
            />
            <small aria-live="polite">
              {projectNameSaveStatus === "saving" ? "Projektname wird im Projektkontext gespeichert …"
                : projectNameSaveStatus === "saved" ? "Projektname im Projektkontext übernommen. Die technische Projekt-ID bleibt unverändert."
                  : projectNameSaveStatus === "error" ? `Projektname konnte nicht gespeichert werden: ${projectNameSaveError}`
                    : "Die lesbare Bezeichnung wird im Projektkontext gespeichert. Die technische Projekt-ID bleibt unverändert."}
            </small>
          </label>
          <label className="agent-questionnaire-note">
            <span>Projektbeschreibung</span>
            <textarea aria-label="Projektbeschreibung" disabled={effectiveBusy} rows={5}
              // Preserve the editable text, including trailing spaces and blank
              // lines. Remove only reviewed metadata and its joining newline.
              value={taskText.replace(/(?:\r?\n)?^[ \t]*- (?:Sensor-Messgrößen|Aktor-Befehle|Geräteanschlüsse|Gerätezuordnungen|Geräte-Spezifikationen):[^\r\n]*/gm, '')}
              maxLength={intakeRequirement !== null ? 16000 : undefined}
              placeholder="Was soll dieses Projekt leisten?"
              onChange={(event) => {
                const requirement = event.target.value;
                const reviewedChoices = taskText.split(/\r?\n/).filter(line => /^[ \t]*- (?:Sensor-Messgrößen|Aktor-Befehle|Geräteanschlüsse|Gerätezuordnungen|Geräte-Spezifikationen):/.test(line));
                const nextTaskText = [requirement, ...reviewedChoices].filter(Boolean).join('\n');
                const nextSource = documentRequestSource(nextTaskText, primaryFiles.map(formatTaskAttachment));
                restoredDocumentSourceEditIntentRef.current = restoredDocumentSourceEditIntent(restoredDocumentSourceBaselineRef.current, { projectId, mode, source: nextSource });
                setTaskText(nextTaskText);
                if (nextTaskText) window.sessionStorage.setItem(projectIntakeKey(projectId), JSON.stringify({ projectId, requirement: nextTaskText }));
                else window.sessionStorage.removeItem(projectIntakeKey(projectId));
                if (intakeRequirement !== null) {
                  setIntakeRequirement(requirement);
                }
              }} />
            <small>Die Beschreibung bleibt lesbar. Bestätigte Geräteanschlüsse, Messgrößen und Stellbefehle werden getrennt gespeichert und bei Korrekturen beibehalten.</small>
          </label>
          <section className="agent-cluster-review" aria-label="Basisangaben">
            <h3>Basisangaben</h3>
            <p>Lege die Anzahl je Geräteart fest. Die Gerätetypen werden aus der Projektbeschreibung ermittelt; ihre Details kannst du anschließend im Cluster prüfen und anpassen.</p>
            {renderEquipmentCountInputs(true)}
            {(equipmentEdits.source !== equipmentReviewSource && Object.keys(equipmentEdits.values).length > 0)
              && <p role="status">Die Quelle wurde geändert. Die angezeigten Mengen werden erst mit der ausdrücklichen Quellenübernahme an diese Quelle gebunden.</p>}
            {currentDocumentProposal && unboundEquipmentBasis
              && <button type="button" className="button secondary" disabled={effectiveBusy}
                onClick={() => { confirmBasisCountsForSource('devices'); }}>Basisangaben für diese Quelle bestätigen</button>}
            <p>Kommunikationssysteme legst du in Schritt 2 fest.</p>
          </section>
          <label className="agent-questionnaire-note">
            <span>Weitere Hinweise</span>
            <textarea
              aria-label="Weitere Hinweise"
              disabled={effectiveBusy}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="Besondere Protokolle, Safety, Timing oder Herstellerlogik …"
              rows={2}
              value={notes}
            />
          </label>
          {referenceReview()}
          <label className="agent-file-drop">
            <input
              accept={SUPPORTED_EVIDENCE_ACCEPT}
              disabled={effectiveBusy}
              multiple
              onChange={(event) => {
                documentRequestRef.current?.abort(); referenceRequestRef.current?.abort();
                setPendingTaskFiles(Array.from(event.target.files ?? []).slice(0, MAX_TASK_ATTACHMENTS));
                event.currentTarget.value = "";
              }}
              type="file"
            />
            <svg aria-hidden="true" className="agent-file-drop-icon" viewBox="0 0 24 24">
              <path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14v4.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V14" />
            </svg>
            <span>
              <strong>Text, PDF, PowerPoint oder Bild hinzufügen</strong>
              <small>Die Auswahl bleibt bis zum Einlesen lokal. Bei Bildern kann das Einlesen eine lokale Bildauswertung starten.</small>
            </span>
          </label>
          {pendingTaskFiles.length > 0 && <div role="status">
            {pendingTaskFiles.map(file => file.name).join(', ')} · Die Auswahl ist bis zum Einlesen nur in diesem Browser verfügbar.
            <button type="button" className="button secondary" disabled={effectiveBusy}
              onClick={() => { void handleTaskFiles(pendingTaskFiles, 'task').then(ok => { if (ok) setPendingTaskFiles([]); }); }}>Ausgewählte Dateien einlesen</button>
            <button type="button" className="button secondary" disabled={effectiveBusy} onClick={() => { setPendingTaskFiles([]); setTaskAttachmentError(''); }}>Auswahl verwerfen</button>
          </div>}
          {readingTaskAttachments && <p role="status">Quelldateien werden eingelesen …</p>}
          {taskAttachmentError && <p className="notice error" role="alert">{taskAttachmentError}</p>}
          {plannedEquipment.documentReviewRequired && <p className="notice" role="status">Die angegebene Quelle wird vollständig verwendet. Noch nicht bestätigte Geräte, Funktionen und Anschlüsse bleiben zur Prüfung offen.</p>}
          {documentReviewControls()}
          {reviewedDocumentEvidence()}
          {taskFiles.some((file) => file.source === "task") && (
            <ul className="agent-file-list">
              {taskFiles.filter((file) => file.source === "task").map((file) => (
                <li key={`${file.name}-${file.size}`}>
                  {file.previewDataUrl && <img alt="" className="agent-attachment-thumb" src={file.previewDataUrl} />}
                  <span>
                    <strong>{file.name}</strong>
                    <span>{file.kind} · {formatFileSize(file.size)}</span>
                    <small>{file.visionModel ? 'Bildbefunde · bitte prüfen' : <>Aufgaben-Anlage{file.content ? ` · vollständig gelesen (${file.content.length.toLocaleString('de-DE')} Zeichen)` : ''}</>}</small>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </fieldset>
      )}
      {activeGroup && (
        <fieldset className="agent-choice-group">
          <legend>{activeGroup.label}</legend>
          {activeGroup.id === 'technologies' && <div className="agent-technology-search">
            <label>Technologien suchen<input type="search" aria-label="Technologien suchen" value={technologySearch}
              maxLength={4096} onChange={event => setTechnologySearch(event.target.value)} placeholder="z. B. (Ethernet ODER CAN) UND NICHT Generic" /></label>
            <small>Fehlertolerante Suche · UND, ODER, NICHT · Klammern und Anführungszeichen. Auswahlen bleiben beim Filtern erhalten.</small>
            <p role="status">{visibleTechnologyOptions.length} von {technologyChoices.length} Technologien · {selectedTechnologies.length} ausgewählt</p>
            {technologySearchResult.error && <p role="alert">{technologySearchResult.error}</p>}
            {!technologySearchResult.error && !visibleTechnologyOptions.length && <p>Keine passende Technologie gefunden.</p>}
            <small>Geplante oder nicht unterstützte Profile sind sichtbar und nicht auswählbar. Die technische Qualifikation wird weiterhin separat geprüft.</small>
          </div>}

          <div className="agent-choice-grid">
            {(activeGroup.id === 'technologies' ? visibleTechnologyOptions : activeGroup.options).map((option) => {
              const checked = selectedFor(activeGroup).includes(option.id);
              return (
                <label className={`agent-choice ${checked ? "selected" : ""}`} key={option.id}>
                  <input
                    checked={checked}
                    value={option.id}
                    disabled={busy || (activeGroup.id === 'technologies' && unavailableTechnologyIds.has(option.id))}
                    onChange={() => toggle(activeGroup, option.id)}
                    type="checkbox"
                  />
                  <span>
                    <strong>{option.label}</strong>
                    <small>{option.detail}</small>
                  </span>
                </label>
              );
            })}
          </div>
          {activeGroup.id === 'technologies' && <section className="agent-cluster-review" aria-label="Kommunikationsmengen">
            <h3>Anzahl der Kommunikationssysteme</h3>
            {renderCommunicationCountInputs(true)}
            {unboundCommunicationBasis && <p role="status">Die angezeigten Mengen gehören noch zur vorherigen Auswahl oder Quelle.</p>}
            <button type="button" className="button secondary" disabled={effectiveBusy}
              onClick={() => { confirmBasisCountsForSource('communication'); }}>Kommunikationsmengen bestätigen</button>
          </section>}
        </fieldset>
      )}
      {activeStepId === "parameters" && (
        <fieldset className="agent-choice-group">
          <legend>Parameter</legend>
          <div className="agent-choice-grid">
            <label className={`agent-choice ${parameterMode === "defaults" ? "selected" : ""}`}>
              <input checked={parameterMode === "defaults"} disabled={busy} onChange={() => setParameterMode("defaults")} type="checkbox" />
              <span>
                <strong>Defaults verwenden</strong>
                <small>Bitrate, Payload und Timing aus dem Technologieprofil übernehmen.</small>
              </span>
            </label>
            <label className={`agent-choice ${parameterMode === "custom" ? "selected" : ""}`}>
              <input checked={parameterMode === "custom"} disabled={busy} onChange={() => setParameterMode("custom")} type="checkbox" />
              <span>
                <strong>Nutzerdefiniert</strong>
                <small>CAN-Parameter manuell vorgeben, leere Felder bleiben Default.</small>
              </span>
            </label>
          </div>
          {parameterMode === "custom" && (
            <div className="agent-parameter-grid">
              <label>
                <span>Bitrate</span>
                <input disabled={busy} inputMode="numeric" onChange={(event) => setCustomParameters((current) => ({ ...current, bitrate: event.target.value }))} placeholder="z. B. 500000" value={customParameters.bitrate} />
              </label>
              <label>
                <span>Payload Byte</span>
                <input disabled={busy} inputMode="numeric" onChange={(event) => setCustomParameters((current) => ({ ...current, payload: event.target.value }))} placeholder="z. B. 64" value={customParameters.payload} />
              </label>
              <label>
                <span>Cycle ms</span>
                <input disabled={busy} inputMode="decimal" onChange={(event) => setCustomParameters((current) => ({ ...current, cycleMs: event.target.value }))} placeholder="z. B. 10" value={customParameters.cycleMs} />
              </label>
              <label>
                <span>Sample Point %</span>
                <input disabled={busy} inputMode="decimal" onChange={(event) => setCustomParameters((current) => ({ ...current, samplePoint: event.target.value }))} placeholder="z. B. 80" value={customParameters.samplePoint} />
              </label>
            </div>
          )}
        </fieldset>
      )}
      {activeStepId === "architecture" && (
        <fieldset className="agent-choice-group agent-architecture-group">
          <legend>Verbindliche Netzarchitektur</legend>
          <div className="agent-architecture-grid">
            {NETWORK_ARCHITECTURES.map((option) => {
              const checked = option.id === networkArchitecture;
              return (
                <label className={`agent-architecture-choice ${checked ? "selected" : ""}`} key={option.id}>
                  <input
                    checked={checked}
                    disabled={effectiveBusy}
                    name="network-architecture"
                    onChange={() => selectNetworkArchitecture(option.id)}
                    type="radio"
                  />
                  <span className="agent-architecture-copy">
                    <strong>{option.label}</strong>
                    <small>{option.detail}</small>
                    <code aria-label={`Schema ${option.label}`}>{option.diagram}</code>
                  </span>
                </label>
              );
            })}
          </div>
          <div className="agent-architecture-ai">
            <div>
              <strong>KI-Architekturentwurf</strong>
              <small>Erstellt eine prüfbare Kombination aus Architekturvarianten. PDF, PowerPoint, Bilder, SVG und Text können als Evidence einfließen.</small>
            </div>
            <div className="agent-architecture-ai-actions">
              <label className="button secondary tiny agent-file-button">
                <input
                  accept={SUPPORTED_EVIDENCE_ACCEPT}
                  disabled={effectiveBusy}
                  multiple
                  onChange={(event) => {
                    void handleTaskFiles(event.target.files, "architecture");
                    event.currentTarget.value = "";
                  }}
                  type="file"
                />
                Evidence hinzufügen
              </label>
              <button className="button secondary tiny" disabled={effectiveBusy} onClick={generateHybridArchitecture} type="button">
                KI-Entwurf erstellen
              </button>
            </div>
          </div>
          {taskAttachmentError && <p className="notice error" role="alert">{taskAttachmentError}</p>}
          {taskFiles.some((file) => file.source === "architecture") && (
            <ul className="agent-file-list agent-architecture-files">
              {taskFiles.filter((file) => file.source === "architecture").map((file) => (
                <li key={`architecture-${file.name}-${file.size}`}>
                  {file.previewDataUrl && <img alt="" className="agent-attachment-thumb" src={file.previewDataUrl} />}
                  <span>
                    <strong>{file.name}</strong>
                    <span>{file.kind} · {formatFileSize(file.size)}</span>
                    <small>{file.analysisHint}</small>
                  </span>
                </li>
              ))}
            </ul>
          )}
          {(networkArchitecture === "hybrid_ai" || networkArchitecture === "gateway_segments_hybrid_ai") && (
            <label className="agent-questionnaire-note">
              <span>KI-Leitplanke</span>
              <textarea
                disabled={effectiveBusy}
                onChange={(event) => setArchitectureAiProposal(event.target.value)}
                placeholder="Beschreibe, welche Teilnehmer lokal über einen Controller oder direkt über ein System-Gateway geführt werden sollen."
                rows={3}
                value={architectureAiProposal}
              />
            </label>
          )}
        </fieldset>
      )}
      {activeStepId === "equipment" && (
        <fieldset className="agent-choice-group">
          <legend>Geräteumfang prüfen</legend>
          {plannedEquipment.documentReviewRequired && <section className="agent-cluster-review agent-source-review" aria-label="Dokumentprüfung erforderlich">
            <h3>Geräte und Funktionen aus der Quelle übernehmen</h3>
            <p>Die vollständige angegebene Quelle ist verbindlich. Die erkannten Angaben werden vor der Übernahme geprüft; fehlende Angaben bleiben offen.</p>
            <dl aria-label="Genannter Sollumfang">{EQUIPMENT_CATEGORIES.map(({ key, label }) => <div key={key}><dt>{label}</dt><dd>{recognizedEquipment.targetCounts[key]}</dd></div>)}</dl>
          </section>}
          {documentReviewControls()}
          {activeDocumentEquipment && !referenceExample && <section className="agent-cluster-review agent-source-review" aria-label="Geräteplan aus Originalquelle">
            <h3>Geräteplan aus der Originalquelle ausarbeiten</h3>
            <p>Die vollständigen Quellenanforderungen und Stückzahlen bleiben verbindlich. NIS schlägt die fachlich benötigten Geräte, Zuordnungen und Kommunikationsdaten vor. Ergänzte Details bleiben bis zur Prüfung Vorschläge; eine Beispielvorlage wird nicht verwendet.</p>
            {!currentReference && !referenceBusy && <button type="button" className="button secondary" disabled={effectiveBusy || !communicationSystemReady || (domainMismatch && !domainMismatchAccepted)}
              onClick={() => void referenceAction(false, 'REAL_PROJECT')}>{referenceError ? 'Geräteplan erneut erstellen' : 'Geräteplan aus Quelle erstellen'}</button>}
            {referenceResultReview()}
          </section>}
          {domainMismatch && !domainMismatchAccepted && (
            <section className="agent-domain-conflict" role="alert">
              <div>
                <strong>Industrieangabe und Anlage widersprechen sich</strong>
                <p>
                  Aus der Anlage wird <b>{detectedDomainOption?.label ?? detectedDomain.domain}</b> erkannt,
                  ausgewählt ist <b>{selectedDomain?.label ?? selectedIndustry}</b>.
                  Ohne Klärung würden Vorschau, Clusterung und Agent unterschiedliche Vorlagen verwenden.
                </p>
                <small>Evidence: {detectedDomain.markers.join(", ")}</small>
              </div>
              <div className="agent-domain-conflict-actions">
                {detectedDomainOption && (
                  <button className="button primary tiny" disabled={effectiveBusy} onClick={() => {
                    setSelectedIndustry(detectedDomainOption.id);
                    setAcceptedDomainMismatch("");
                  }} type="button">
                    {detectedDomainOption.label} übernehmen
                  </button>
                )}
                <button className="button secondary tiny" disabled={effectiveBusy} onClick={() => setAcceptedDomainMismatch(domainMismatchSignature)} type="button">
                  {selectedDomain?.label ?? selectedIndustry} bewusst beibehalten
                </button>
              </div>
            </section>
          )}
          {domainMismatchAccepted && (
            <p className="agent-domain-override"><strong>Bewusste Abweichung:</strong> {selectedDomain?.label ?? selectedIndustry} wird trotz erkannter {detectedDomainOption?.label ?? detectedDomain.domain}-Evidence verwendet.</p>
          )}
          {reviewedDocumentEvidence()}
          {!acceptedReference && !plannedEquipment.sourcePlanningRequired && documentFunctionFacts.length > 0 && <section className="agent-cluster-review agent-source-review" aria-label="Funktionen zuordnen">
            <h3>Ausführende Controller und Gateways</h3>
            <p>Quellengebundene Aufgaben behalten ihren belegten Ausführer. Wähle bei offenen Zuordnungen den ausführenden Controller oder das Gateway.</p>
            {documentFunctionFacts.map(fact => <label key={documentFactIdentity(fact)} className="agent-device-choice"><span>{fact.name}</span>
              {fact.source_context?.length ? <small>{fact.source_context.join(' / ')}</small> : null}
              <select aria-label={`Controller für Funktion ${fact.name}`} disabled={effectiveBusy}
                value={activeDocumentFunctions[documentFactIdentity(fact)] ?? activeDocumentEquipment?.function_assignments?.[documentFactIdentity(fact)] ?? ''}
                onChange={event => setDocumentFunctions({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentFunctions, [documentFactIdentity(fact)]: event.target.value } })}>
                <option value="">Zuordnung offen</option>{documentFunctionHosts.map(host => <option key={host} value={host}>{host}</option>)}
              </select>
            </label>)}
            {documentFunctionFacts.length > 0 && <button className="button secondary" type="button" disabled={effectiveBusy} onClick={adoptDocumentEquipment}>Funktionszuordnungen übernehmen</button>}
          </section>}
          {documentQuestions.length > 0 && <section className="agent-cluster-review" aria-label="Gezielte Dokument-Rückfragen">
            <h3>Geräteangaben gezielt klären</h3>
            <p>Wie viele Teilnehmer sollen aus jeder genannten Geräteart in das Kommunikationsmodell aufgenommen werden? Eine leere Angabe bleibt offen. Bei 0 wird kein Teilnehmer daraus erzeugt; der Quellenbefund bleibt erhalten. Geräteart, Anschlüsse und Funktionen werden im normalen Review geprüft.</p>
            <label><input type="checkbox" checked={documentMinimum} disabled={effectiveBusy} onChange={event => setDocumentMinimum(event.target.checked)} /> Angaben sind ein Mindestumfang; zusätzlicher fachlicher Bedarf muss getrennt vorgeschlagen und bestätigt werden.</label>
            {documentQuestions.map(question => <div key={question.id} className="agent-device-choice"><label><span>{question.label}</span>
              {question.source_context?.length ? <small>Kontext: {question.source_context.join(' / ')}</small> : null}
              {question.role === 'OTHER' ? <select aria-label={`Geräteart ${question.label}`} disabled={effectiveBusy} value={activeDocumentRoles[question.id] ?? ''}
                onChange={event => setDocumentRoles({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentRoles, [question.id]: event.target.value } })}>
                <option value="">Geräteart offen</option><option value="CONTROLLER">Controller</option><option value="GATEWAY">Gateway</option><option value="SENSOR">Sensor</option><option value="ACTUATOR">Aktor</option>
              </select> : null}
              <input type="number" min="0" max="1000" step="1" aria-label={`Anzahl ${question.label}`} disabled={effectiveBusy}
                value={activeDocumentAnswers[question.id] === 'covered' ? '' : activeDocumentAnswers[question.id] ?? ''} onChange={event => setDocumentAnswers({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentAnswers, [question.id]: event.target.value } })} /></label>
              {question.covered_by?.length ? <label><input type="checkbox" checked={activeDocumentAnswers[question.id] === 'covered' && (!question.coverage_group_id || activeDocumentAnswers[`coverage-group:${question.id}`] === question.coverage_group_id)} disabled={effectiveBusy}
                onChange={event => setDocumentAnswers({ source: documentSourceIdentity, project: projectId, values: { ...activeDocumentAnswers, [question.id]: event.target.checked ? 'covered' : '', ...(question.coverage_group_id ? { [`coverage-group:${question.id}`]: event.target.checked ? question.coverage_group_id : '' } : {}) } })} />
                Vorhandene Teilnehmer und getrennt beantwortete Gerätegruppen decken diese Übersicht ab: {question.covered_by.map(reference => documentQuestions.find(item => item.id === reference)?.label ?? reference).join(', ')}</label> : null}
              <small>Quelle: {question.source_quote}</small></div>)}
            {!currentDocumentProposal && <button className="button secondary" type="button" disabled={effectiveBusy} onClick={adoptDocumentEquipment}>Geprüfte Dokumentangaben übernehmen</button>}
            {!currentDocumentProposal && documentIntakeError && <p role="alert">{documentIntakeError}</p>}
          </section>}
          {plannedEquipment.unresolvedInventoryGroups.length > 0 && <section className="agent-cluster-review" aria-label="Offene Gerätegruppen" role="alert">
            <h3>Geräteumfang aus dem Dokument noch offen</h3>
            <ul>{plannedEquipment.unresolvedInventoryGroups.map(finding => <li key={finding}>{finding}</li>)}</ul>
          </section>}
          {openDeviceNames.length > 0 && <section className="agent-cluster-review agent-open-device-summary" aria-label="Offene Geräteangaben">
            <h3>Offene Geräteangaben · {openDeviceNames.length}</h3>
            <p>Diese Angaben müssen geklärt werden. Öffne das Gerät im Cluster und lege Messgröße, Stellbefehl oder Anschluss dort fest.</p>
            {(connectionProposals.length > 0 || commandProposals.length > 0) && <div className="agent-device-proposals">
              <p>NIS schlägt {connectionProposals.length} Anschlüsse und {commandProposals.length} Stellbefehle aus Gerätefunktion und gewählten Netzen vor. Prüfe die Zuordnung und die Kodierung vor der Bestätigung. Offene Angaben ohne belastbaren Vorschlag bleiben gesperrt.</p>
              <details><summary>Alle Entwurfsvorschläge anzeigen</summary><ul>
                {connectionProposals.map(proposal => <li key={`connection:${proposal.name}`}>{proposal.name}: {proposal.technology} · {proposal.reason}</li>)}
                {commandProposals.map(proposal => <li key={`command:${proposal.name}`}>{proposal.name}: {proposal.choice} · {proposal.reason}</li>)}
              </ul></details>
              <button className="button secondary" type="button" disabled={effectiveBusy} onClick={acceptDeviceProposals}>Geprüfte Entwurfsvorschläge übernehmen</button>
            </div>}
            <ul>{openDeviceNames.map((name) => {
              const clusterId = clusterLocationByDevice.get(name);
              const missing = [
                unresolvedSensorMeasurements.some((row) => row.name === name) && 'Messgröße',
                unresolvedCommands.includes(name) && 'Stellbefehl',
                unresolvedConnections.some((chain) => chain.hardware_name === name) && 'Anschluss',
              ].filter(Boolean).join(', ');
              return <li key={name}><span>{name}: {missing}</span>{clusterId && <button className="button secondary tiny" type="button" onClick={() => {
                setActiveEquipmentClusterId(clusterId);
                window.setTimeout(() => {
                  const element = document.getElementById(`cluster-participant-${encodeURIComponent(clusterId)}-${encodeURIComponent(name)}`);
                  const branch = element?.closest('details');
                  if (branch) branch.open = true;
                  element?.scrollIntoView({ block: 'center', behavior: 'smooth' });
                  element?.focus({ preventScroll: true });
                }, 0);
              }}>Im Cluster öffnen</button>}</li>;
            })}</ul>
            {unresolvedConnections.length > 0 && selectedDeviceConnectionTypes.length === 1 && <button className="button secondary" type="button" disabled={effectiveBusy}
              onClick={() => applyConnectionToOpenDevices(selectedDeviceConnectionTypes[0])}>
              {selectedDeviceConnectionTypes[0]} für alle offenen Anschlüsse übernehmen
            </button>}
          </section>}
          <p className="agent-equipment-count-help">Konkrete Geräte sind einzeln mit Funktion erkannt. „Soll laut Text“ zählt auch pauschale Angaben. Die verbindliche Zahl muss zu den konkret benannten Geräten passen; eine Differenz bleibt zur Klärung offen.</p>
          {renderEquipmentCountInputs()}
          {!equipmentReady && <p role="alert">Die Anzahl muss je Gerätetyp zwischen 0 und 1000 liegen. Mindestens ein Gerät ist erforderlich.</p>}
          {!equipmentIdentityReady && EQUIPMENT_CATEGORIES.some(({ key }) => identifiedCounts[key] !== equipmentCounts[key]) && <p role="alert">Geräteumfang noch unvollständig: {EQUIPMENT_CATEGORIES.filter(({ key }) => identifiedCounts[key] !== equipmentCounts[key]).map(({ key, label }) => `${label}: ${identifiedCounts[key]} erkannt, ${equipmentCounts[key]} vorgegeben`).join('; ')}. Eine Anzahl allein beschreibt noch keine Gerätefunktion. Ergänze in der Anforderung, was die Sensoren messen und was die Aktoren steuern, zum Beispiel „3 Temperatursensoren und 4 Ventilaktoren“.{networkArchitecture === 'sensor_ecu_actuator' && equipmentCounts.gateways === 0 && ' Für diesen lokalen Regelkreis ist kein Gateway erforderlich.'}</p>}
          {identifiedCounts.ecus < equipmentCounts.ecus && <section aria-label="Controller ergänzen" className="agent-cluster-review">
            <label>Controller im Auftrag ergänzen<input aria-label="Name des zusätzlichen Controllers" value={newControllerName} disabled={effectiveBusy} onChange={event => setNewControllerName(event.target.value)} placeholder="z. B. RaspberryPi" /></label>
            <button type="button" disabled={effectiveBusy || !newControllerName.trim()} onClick={addRequestedController}>Controller ergänzen</button>
            {controllerAdditionError && <p role="alert">{controllerAdditionError}</p>}
          </section>}
          {!equipmentIdentityReady && <button className="button secondary" type="button" disabled={effectiveBusy} onClick={() => void navigateQuestionnaireStep(questionnaireSteps.findIndex(item => item.id === 'project'))}>Anforderung korrigieren</button>}
          {unclusteredDeviceRows.length > 0 && <section className="agent-cluster-review" aria-label="Geräte ohne Cluster">
            <h3>Geräte ohne Cluster · {unclusteredDeviceRows.length}</h3>
            {unclusteredDeviceRows.map((row) => <div className="agent-device-connection" key={row.name}><span>{row.label}</span>{renderDeviceControls(row.name)}</div>)}
          </section>}
          {intakeRequirement && equipmentValues.actuators === '' && <p role="alert">Ventile oder Aktoren sind genannt, ihre Anzahl ist noch offen. Bitte die verbindliche Anzahl ergänzen.</p>}
          {!communicationSystemReady && <p role="alert">Die Anzahl der Kommunikationssysteme muss je Technologie zwischen 0 und 1000 liegen.</p>}
          {!equipmentOwnershipReady && <p role="alert">Vor der Übergabe müssen alle Teilnehmer aktiver Cluster einem Controller zugeordnet oder der betreffende Cluster abgewählt werden.</p>}
          {equipmentOwnershipReady && !equipmentClusterValidationReady && <p role="alert">Mindestens ein aktiver Cluster besitzt noch eine fachlich unzulässige Buswahl. Öffne den markierten Cluster und wähle ein geeignetes Netz.</p>}
          <dl className="agent-equipment-facts">
            <div><dt>Architektur</dt><dd>{selectedArchitecture?.label}</dd></div>
            <div><dt>Kommunikationssysteme im Auftrag</dt><dd>{communicationSystemCounts.map((item) => `${item.label}: ${item.count}`).join(", ") || "Keine vorgegeben"}</dd></div>
            <div><dt>Netzverbindungen geplant</dt><dd>{plannedNetworkConnections}</dd></div>
            <div><dt>Parameter</dt><dd>{parameterMode === "defaults" ? "Technologie-Defaults" : "Nutzerdefiniert"}</dd></div>
          </dl>
          {equipmentClusters.length === 0 && <section className="agent-equipment-clusters" aria-label="Intelligente Systemcluster">
            <strong>Systemcluster schrittweise prüfen</strong>
            <p>{plannedEquipment.sourcePlanningRequired
              ? 'Die Quelle legt den Umfang fest. NIS arbeitet daraus den Geräteplan aus. Nach dessen Prüfung und Übernahme erscheinen hier die benannten Systemcluster mit Controllern, Funktionen, Sensoren und Aktoren.'
              : 'Noch keine konkreten Teilnehmer zur Zuordnung vorhanden. Prüfe und übernimm die Dokumentbefunde oder ergänze konkrete Geräte in der Anforderung. Controller, Funktionen, Anschlüsse und Buszuordnungen erscheinen anschließend hier.'}</p>
          </section>}
          {equipmentClusters.length > 0 && (
            <section className="agent-equipment-clusters" aria-label="Intelligente Systemcluster">
              <div className="agent-equipment-clusters-head">
                <div>
                  <strong>Systemcluster schrittweise prüfen</strong>
                  <span>Je Cluster zuerst Controller-Besitz und Teilnehmer, danach Bus und HMI-Routing bestätigen.</span>
                </div>
                <small>{equipmentClusterAssignments.filter((item) => item.selected).length}/{equipmentClusterAssignments.length} aktiv</small>
              </div>
              <p className="agent-cluster-valid">
                RAG: {learnedEquipmentAssignments.length} bestätigte Zuordnung(en) aus {assignmentLearningCorpusSize} früheren Projekt(en) wiederverwendet.
              </p>
              <label className="agent-cluster-selector">
                <span>Cluster</span>
                <select disabled={effectiveBusy} onChange={(event) => setActiveEquipmentClusterId(event.target.value)} value={activeEquipmentCluster?.id ?? ""}>
                  {equipmentClusters.map((cluster, index) => {
                    const assignment = equipmentClusterAssignments.find((item) => item.cluster_id === cluster.id);
                    return <option key={cluster.id} value={cluster.id}>{assignment?.validation?.valid === false ? "⚠ " : ""}{index + 1}. {cluster.label} · {cluster.devices.length} Teilnehmer</option>;
                  })}
                </select>
              </label>
              {activeEquipmentCluster && (() => {
                const cluster = activeEquipmentCluster;
                const assignment = equipmentClusterAssignments.find((item) => item.cluster_id === cluster.id);
                const selected = assignment?.selected ?? true;
                const networkId = assignment?.network_id ?? cluster.recommendedNetworkId;
                const assignedNetwork = communicationSystemCounts.find((item) => item.id === networkId);
                const busName = assignment?.bus_name ?? suggestedClusterBusName(cluster.label, 1, (assignedNetwork?.count ?? 0) > 1);
                const issues = equipmentClusterBusIssues(assignment ? reviewedEquipmentCluster(cluster, assignment, plannedEquipment.chains) : cluster, networkId, assignedNetwork?.label);
                const warningFor = (name: string) => issues.flatMap(issue => issue.affected.filter(item => item.name === name).map(item => item.detail)).join("; ");
                const participantId = (name: string) => `cluster-participant-${encodeURIComponent(cluster.id)}-${encodeURIComponent(name)}`;
                const showParticipant = (name: string) => {
                  const element = document.getElementById(participantId(name));
                  const branch = element?.closest("details");
                  if (branch) branch.open = true;
                  element?.scrollIntoView({ block: "center", behavior: "smooth" });
                  element?.focus({ preventScroll: true });
                };
                const controllerTree = assignment?.tree ?? cluster.controllers;
                const unresolved = assignment?.unassigned ?? cluster.unassigned;
                const ownerSelections = clusterEditValues[cluster.id]?.owners ?? {};
                const verdicts = clusterEditValues[cluster.id]?.verdicts ?? {};
                const branchTargets = clusterEditValues[cluster.id]?.branchTargets ?? {};
                return (
                  <article className={`agent-cluster-review ${selected ? "selected" : ""}`}>
                    <header>
                      <label>
                        <input checked={selected} disabled={effectiveBusy} onChange={(event) => updateEquipmentCluster(cluster.id, { busName, networkId, selected: event.target.checked })} type="checkbox" />
                        <span><strong>{cluster.label}</strong><small>{cluster.devices.length} Teilnehmer · {controllerTree.length} Controller</small></span>
                      </label>
                      <p>{cluster.recommendation}</p>
                    </header>
                    <div className="agent-cluster-bus-grid">
                      <label>Bustechnik
                        <select aria-label={`${cluster.label}: Bustechnik`} disabled={effectiveBusy || !communicationSystemCounts.length} onChange={(event) => updateEquipmentCluster(cluster.id, { networkId: event.target.value, selected })} value={networkId}>
                          {!assignedNetwork && networkId && <option value={networkId} disabled>{assignment?.network_label} · bitte neu auswählen</option>}
                          {communicationSystemCounts.length
                            ? communicationSystemCounts.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)
                            : <option value="">Noch kein Netz</option>}
                        </select>
                      </label>
                      <label>Busname
                        <input aria-label={`${cluster.label}: vorgeschlagener Busname`} disabled={effectiveBusy} onChange={(event) => updateEquipmentCluster(cluster.id, { busName: event.target.value, networkId, selected })} value={busName} />
                      </label>
                    </div>
                    {issues.length > 0 ? (
                      <ul className="agent-cluster-warnings" aria-label={`${cluster.label}: Validierung`}>
                        {issues.map(issue => <li key={issue.code}>
                          <strong>{issue.message}</strong><p>{issue.action}</p>
                          {issue.affected.length > 0 && <details><summary>Betroffene Teilnehmer und Werte anzeigen ({new Set(issue.affected.map(item => item.name)).size})</summary>
                            <ul>{issue.affected.map((item, index) => <li key={`${item.name}-${index}`}>
                              <button type="button" className="agent-warning-location" onClick={() => showParticipant(item.name)}>{item.name} ↗</button>
                              <span>{item.detail}</span>
                            </li>)}</ul>
                          </details>}
                        </li>)}
                      </ul>
                    ) : <p className="agent-cluster-valid">Controller-Zuordnung und Bustechnik sind für diesen Vorschlag konsistent.</p>}
                    <div className="agent-cluster-tree" role="tree" aria-label={`${cluster.label}: Controller-Struktur`}>
                      {controllerTree.length ? controllerTree.map((controller) => (
                        <details key={`${cluster.id}:${controller.name}`} open>
                          <summary id={participantId(controller.name)}><strong>{controller.name}</strong><span>Controller · {controller.interfaceType}</span>{warningFor(controller.name) && <small className="agent-participant-warning">⚠ {warningFor(controller.name)}</small>}</summary>
                          {renderDeviceControls(controller.name)}
                          <div className="agent-assignment-review agent-assignment-review-group">
                            <span><strong>Gruppenzuordnung</strong><small>Controller mit allen Teilnehmern</small></span>
                            <div className="agent-assignment-segmented" role="group" aria-label={`${controller.name}: Gruppenzuordnung bewerten`}>
                              <button aria-pressed={!branchTargets[controller.name]} className={!branchTargets[controller.name] ? "active" : ""} disabled={effectiveBusy} onClick={() => updateEquipmentCluster(cluster.id, { branchTargets: { ...branchTargets, [controller.name]: "" } })} type="button">✓ Passt</button>
                              <button aria-pressed={Boolean(branchTargets[controller.name])} className={branchTargets[controller.name] ? "rejected" : ""} disabled={effectiveBusy} onClick={() => setClusterReviewDialog({ kind: "branch", clusterId: cluster.id, name: controller.name, target: branchTargets[controller.name] || "" })} type="button">↗ Neu zuordnen</button>
                            </div>
                          </div>
                          {!!controller.functions?.length && <section className="agent-controller-functions"><strong>Funktionen · {controller.functions.length}</strong><small>Editierbare Entwurfsvorgaben; Anzeigeziele unten einzeln aktivieren.</small><ul>{controller.functions.map(fn => <li key={fn.name}><span>{fn.name}<small>{fn.signals.join(" · ")}</small></span></li>)}</ul></section>}
                          <div>
                            <section><strong>Sensoren · {controller.sensors.length}</strong><ul>{controller.sensors.map((leaf) => <li key={leaf.name} id={participantId(leaf.name)} tabIndex={-1} data-warning={Boolean(warningFor(leaf.name)) || undefined} title={leaf.reason}><span>{leaf.name}<small>{leaf.interfaceType} · {Math.round(leaf.confidence * 100)} %</small>{warningFor(leaf.name) && <small className="agent-participant-warning">⚠ {warningFor(leaf.name)}</small>}</span>{renderDeviceControls(leaf.name)}<span className="agent-assignment-review"><button className={verdicts[leaf.name] !== false ? "active" : ""} disabled={effectiveBusy} onClick={() => updateEquipmentCluster(cluster.id, { verdicts: { ...verdicts, [leaf.name]: true } })} type="button">Trifft zu</button><button className={verdicts[leaf.name] === false ? "rejected" : ""} disabled={effectiveBusy} onClick={() => setClusterReviewDialog({ kind: "leaf", clusterId: cluster.id, name: leaf.name, target: ownerSelections[leaf.name] || controller.name })} type="button">Trifft nicht zu</button></span></li>)}</ul></section>
                            <section><strong>Aktoren · {controller.actuators.length}</strong><ul>{controller.actuators.map((leaf) => <li key={leaf.name} id={participantId(leaf.name)} tabIndex={-1} data-warning={Boolean(warningFor(leaf.name)) || undefined} title={leaf.reason}><span>{leaf.name}<small>{leaf.interfaceType} · {Math.round(leaf.confidence * 100)} %</small>{warningFor(leaf.name) && <small className="agent-participant-warning">⚠ {warningFor(leaf.name)}</small>}</span>{renderDeviceControls(leaf.name)}<span className="agent-assignment-review"><button className={verdicts[leaf.name] !== false ? "active" : ""} disabled={effectiveBusy} onClick={() => updateEquipmentCluster(cluster.id, { verdicts: { ...verdicts, [leaf.name]: true } })} type="button">Trifft zu</button><button className={verdicts[leaf.name] === false ? "rejected" : ""} disabled={effectiveBusy} onClick={() => setClusterReviewDialog({ kind: "leaf", clusterId: cluster.id, name: leaf.name, target: ownerSelections[leaf.name] || controller.name })} type="button">Trifft nicht zu</button></span></li>)}</ul></section>
                          </div>
                        </details>
                      )) : <p>Kein Controller in diesem Systemzweig erkannt.</p>}
                    </div>
                    {unresolved.length > 0 && (
                      <ClusterUnassignedReview
                        busy={effectiveBusy}
                        clusterId={cluster.id}
                        clusterLabel={cluster.label}
                        controllerOptions={ecuOwnerOptions}
                        key={cluster.id}
                        leaves={unresolved}
                        warningFor={warningFor}
                        onAssign={(batchOwners) => {
                          updateEquipmentCluster(cluster.id, { owners: { ...ownerSelections, ...batchOwners } });
                          persistEquipmentLearning(Object.entries(batchOwners).map(([endpointName, controllerName]) => ({
                            endpoint_name: endpointName,
                            controller_name: controllerName,
                            device_type: plannedEquipment.chains.find((chain) => chain.hardware_name === endpointName)?.device_type,
                            accepted: true,
                          })), "wizard-batch-review");
                        }}
                        onOpenLeaf={(name, target) => setClusterReviewDialog({ kind: "leaf", clusterId: cluster.id, name, target })}
                        ownerSelections={ownerSelections}
                        renderDeviceControls={renderDeviceControls}
                      />
                    )}
                    {cluster.functionalIssues.length > 0 && <div role="alert"><strong>TX/RX-Zuordnung offen</strong><ul>{cluster.functionalIssues.map(issue => <li key={issue}>{issue}</li>)}</ul></div>}
                    {(assignment?.functional_routes?.length ?? 0) > 0 && <details className="agent-cluster-hmi">
                      <summary>TX/RX · {assignment?.functional_routes?.length} geplante ECU-Beziehungen · Freigabe offen</summary>
                      <p>Vorschläge mit dem Wizard-Auftrag bestätigen. Physischer Pfad und Kapazität werden erst am erzeugten Modell nachgewiesen.</p>
                      {assignment?.functional_routes?.map(route => <div key={`${route.source}:${route.target}`}>
                        <strong>TX {route.source} → RX {route.target}</strong><p>{route.reason} · {route.provenance} · Konfidenz {route.confidence}</p>
                        {[...route.signals, ...(route.excluded_signals ?? [])].map(signal => <label key={signal}>
                          <input type="checkbox" role="switch" aria-label={`${signal} → ${route.target}`} checked={route.signals.includes(signal)} disabled={effectiveBusy}
                            onChange={event => updateEquipmentCluster(cluster.id, { functionalSignals: { ...clusterEditValues[cluster.id]?.functionalSignals, [hmiSignalKey(route, signal)]: event.target.checked } })} />
                          {signal} · {route.signals.includes(signal) ? 'Ein · prüfen' : 'Aus'}
                        </label>)}
                      </div>)}
                    </details>}
                    {(assignment?.hmi_routes?.length ?? 0) > 0 && (
                      <section className="agent-cluster-hmi" aria-label={`${cluster.label}: HMI-Routing`}>
                        <strong>Nutzeranzeige über Routing</strong>
                        <p>Nur benötigte Funktionsausgänge einschalten. Aus bedeutet: keine zusätzliche Übertragung an dieses Anzeigeziel. Berechnungen in der Funktion und die Kommunikation mit anderen Empfängern bleiben erhalten.</p>
                        {assignment?.hmi_routes?.map((route) => (
                          <div key={`${route.source}:${route.target}`}>
                            <span>{route.path.join(" → ")}</span>
                            {[...route.signals, ...(route.excluded_signals ?? [])].sort((a, b) => a.localeCompare(b, "de")).map(signal => <label className="agent-hmi-switch" key={signal}>
                              <input type="checkbox" role="switch" aria-label={`${signal} → ${route.target}`} checked={route.signals.includes(signal)} disabled={effectiveBusy} onChange={event => updateEquipmentCluster(cluster.id, { hmiSignals: { ...clusterEditValues[cluster.id]?.hmiSignals, [hmiSignalKey(route, signal)]: event.target.checked } })} />
                              <span className="agent-hmi-switch-track" aria-hidden="true" />
                              <span>{signal}</span><small>{route.signals.includes(signal) ? "Ein · anzeigen" : "Aus"}</small>
                            </label>)}
                          </div>
                        ))}
                      </section>
                    )}
                    {clusterReviewDialog?.clusterId === cluster.id && (() => {
                      const meaning = equipmentTermMeaning(clusterReviewDialog.name);
                      return <div className="agent-cluster-correction-backdrop" role="presentation" onMouseDown={(event) => { if (event.currentTarget === event.target) setClusterReviewDialog(null); }}>
                        <section aria-label="Zuordnung korrigieren" aria-modal="true" className="agent-cluster-correction-dialog" role="dialog">
                          <header><div><strong>Zuordnung korrigieren</strong><small>{clusterReviewDialog.name}</small></div><button aria-label="Dialog schließen" onClick={() => setClusterReviewDialog(null)} type="button">×</button></header>
                          <dl><div><dt>English</dt><dd>{meaning.english}</dd></div><div><dt>Deutsch</dt><dd>{meaning.german}</dd></div><div><dt>Fachgebiet</dt><dd>{meaning.system}</dd></div></dl>
                          <label>{clusterReviewDialog.kind === "leaf" ? "Neuen Controller auswählen" : "Neue Systemgruppe auswählen"}
                            <select autoFocus onChange={(event) => setClusterReviewDialog((current) => current ? { ...current, target: event.target.value } : current)} value={clusterReviewDialog.target}>
                              <option value="">Bitte auswählen …</option>
                              {clusterReviewDialog.kind === "leaf"
                                ? ecuOwnerOptions.filter((ecu) => ecu.hardware_name !== clusterReviewDialog.name).map((ecu) => <option key={ecu.hardware_name} value={ecu.hardware_name}>{ecu.hardware_name}</option>)
                                : equipmentClusters.filter((candidate) => candidate.id !== cluster.id).map((candidate) => <option key={candidate.id} value={candidate.id}>{candidate.label}</option>)}
                            </select>
                          </label>
                          <footer><button onClick={() => setClusterReviewDialog(null)} type="button">Abbrechen</button><button disabled={!clusterReviewDialog.target} onClick={() => {
                            if (clusterReviewDialog.kind === "leaf") {
                              const previousOwner = controllerTree.find((candidate) => [...candidate.sensors, ...candidate.actuators].some((leaf) => leaf.name === clusterReviewDialog.name))?.name;
                              updateEquipmentCluster(cluster.id, { owners: { ...ownerSelections, [clusterReviewDialog.name]: clusterReviewDialog.target }, verdicts: { ...verdicts, [clusterReviewDialog.name]: false } });
                              persistEquipmentLearning([
                                ...(previousOwner && previousOwner !== clusterReviewDialog.target ? [{ endpoint_name: clusterReviewDialog.name, controller_name: previousOwner, accepted: false }] : []),
                                { endpoint_name: clusterReviewDialog.name, controller_name: clusterReviewDialog.target, accepted: true },
                              ], "wizard-manual-correction");
                            }
                            else updateEquipmentCluster(cluster.id, { branchTargets: { ...branchTargets, [clusterReviewDialog.name]: clusterReviewDialog.target } });
                            setClusterReviewDialog(null);
                          }} type="button">Neue Zuordnung übernehmen</button></footer>
                        </section>
                      </div>;
                    })()}
                  </article>
                );
              })()}
            </section>
          )}
        </fieldset>
      )}
      {phase === 'questionnaire' && activeStepId === 'status' && !submittedContext && (
        <section className="agent-wizard-status" aria-label="Auftrag vor dem Start prüfen">
          <div className="agent-wizard-status-summary">
            <div className="agent-wizard-analysis-summary">
              <span className="eyebrow">Projektentwurf prüfen</span>
              <strong>{projectName || 'Projektname fehlt'}</strong>
              <div className="agent-wizard-analysis-counts" aria-label="Geplanter Geräteumfang">
                {EQUIPMENT_CATEGORIES.map(({ key, label }) => (
                  <span key={key}><small>{label}</small><b>{Number.isFinite(equipmentCounts[key]) ? equipmentCounts[key] : '–'}</b></span>
                ))}
                {[
                  { label: 'Funktionen', value: plannedDraft.functions.length },
                  { label: 'Interfaces', value: plannedDraft.interfaceCount },
                  { label: 'Nachrichten', value: plannedDraft.messages.length },
                  { label: 'Signale', value: plannedDraft.signals.filter(row => !row.local).length },
                  { label: 'Netzverbindungen', value: plannedNetworkConnections },
                  { label: 'Routen', value: equipmentClusterAssignments.reduce((count, cluster) => count + (cluster.hmi_routes?.length ?? 0) + (cluster.functional_routes?.length ?? 0), 0) },
                ].map(({ label, value }) => (
                  <span key={label} title="Aktueller Entwurf; noch keine gespeicherten Modellobjekte oder Ausführung"><small>{label}</small><b>{plannedEquipment.documentReviewRequired && value === 0 ? 'offen' : value}</b></span>
                ))}
              </div>
              <div className="agent-equipment-list" aria-label="Erkannte Geräte im Entwurf">
                {EQUIPMENT_CATEGORIES.map(({ key, label, type }) => {
                  const names = [...new Set(plannedEquipment.chains
                    .filter((chain) => type === "Controller" ? isEngineeringControllerDevice(chain.device_type) : chain.device_type === type)
                    .map((chain) => chain.hardware_name))].sort((a, b) => a.localeCompare(b, "de"));
                  return <details key={key}><summary>{label} · {names.length}</summary>
                    <ul>{names.map((name) => <li key={name}>{name}</li>)}</ul>
                  </details>;
                })}
              </div>
            </div>
            <div className="agent-wizard-overall">
              <strong>0 %</strong>
              <span>Noch nicht gestartet</span>
              <progress aria-label="Gesamtfortschritt 0 Prozent" max="100" value={0} />
            </div>
          </div>
          <section className="agent-cluster-review" aria-label="Funktionen Nachrichten und Signale im Entwurf">
            <h3>Funktionen und Kommunikation prüfen</h3>
            <p>Erkannt: Angabe aus der Quelle. Entwurf: vorgeschlagene Auslegung. Übernommen: geprüfter Geräteplan.
              Diese Angaben bestätigen keine gespeicherten Modellobjekte, Ausführung oder Simulation.</p>
            {plannedEquipment.documentReviewRequired && <p>Die Quellenprüfung ist noch offen. Fehlende Einträge sind keine bestätigte Nullmenge.</p>}
            <details><summary>Funktionen · {plannedDraft.functions.length}</summary>
              {plannedDraft.functions.length ? <ul>{plannedDraft.functions.map(fn => <li key={fn.id}>
                <strong>{fn.name}</strong> · {fn.hardware || 'Ausführender Teilnehmer offen'} · {{ SOURCE: 'erkannt', PROPOSED: 'Entwurf', REVIEWED: 'übernommen' }[fn.state]}
                {fn.realization === 'COMPOSITE' && ' · zusammengesetzte Quellenfunktion'}
                <p>Eingänge: {fn.inputs.map(id => plannedDraftIndex.signals.get(id)?.name).join(' · ') || 'nicht gebunden'}
                  {' — '}Ausgänge: {fn.outputs.map(id => plannedDraftIndex.signals.get(id)?.name).join(' · ') || 'nicht gebunden'}</p>
                {fn.source && <blockquote>{fn.source}</blockquote>}
              </li>)}</ul> : <p>Noch keine Funktionen im aktuellen Entwurf verfügbar.</p>}
            </details>
            <details><summary>Nachrichten · {plannedDraft.messages.length}</summary>
              {plannedDraft.messages.length ? <ul>{plannedDraft.messages.map(message => <li key={message.id}>
                <strong>{message.name}</strong> · {message.hardware} · {{ SOURCE: 'erkannt · Auslegung offen', PROPOSED: 'Entwurf', REVIEWED: 'übernommen' }[message.state]}
                <p>Funktion: {(message.functionId && plannedDraftIndex.functions.get(message.functionId)?.name) || 'keine bestätigte Funktionsbindung'}
                  {' · '}Empfänger: {message.consumers.join(' · ') || 'offen'}{' · '}Anschluss: {message.interfaceName || 'offen'}</p>
                <p>Signale: {message.signals.map(id => plannedDraftIndex.signals.get(id)?.name).join(' · ') || 'noch nicht gebunden'}</p>
                {message.source && <blockquote>{message.source}</blockquote>}
              </li>)}</ul> : <p>Noch keine Nachrichten im aktuellen Entwurf verfügbar.</p>}
            </details>
            <details><summary>Signale · {plannedDraft.signals.filter(row => !row.local).length} · lokale Daten · {plannedDraft.localDataCount}</summary>
              {plannedDraft.signals.length ? <ul>{plannedDraft.signals.map(signal => <li key={signal.id}>
                <strong>{signal.name}</strong> · {signal.hardware} · {signal.local ? 'lokaler Datenaustausch ohne Busnachricht' : 'Transportdaten'}
                {' · '}{{ SOURCE: 'erkannt · Auslegung offen', PROPOSED: 'Entwurf', REVIEWED: 'übernommen' }[signal.state]}
                <p>Nachricht: {signal.local ? 'nicht erforderlich' : (signal.messageId && plannedDraftIndex.messages.get(signal.messageId)?.name) || 'offen'}</p>
                {signal.encoding ? <EngineeringValueDetails title="Kodierung aus dem aktuellen Entwurf" value={signal.encoding} />
                  : <p>Kodierung und Datenvertrag noch offen.</p>}
                {signal.source && <blockquote>{signal.source}</blockquote>}
              </li>)}</ul> : <p>Noch keine Signale im aktuellen Entwurf verfügbar.</p>}
            </details>
            {plannedDraft.findings.length > 0 && <ul>{plannedDraft.findings.map(finding => <li key={finding}>{finding}</li>)}</ul>}
          </section>
          <dl className="agent-wizard-context" aria-label="Eckdaten des Entwurfs">
            <div><dt>Projektname</dt><dd>{projectName || 'Projektname fehlt'}</dd></div>
            <div><dt>Industrie</dt><dd>{domains.find((domain) => domain.id === selectedIndustry)?.label ?? selectedIndustry}</dd></div>
            <div><dt>Technologien</dt><dd>{technologyGroup.options.filter((option) => selectedTechnologies.includes(option.id)).map((option) => option.label).join(' · ') || 'Keine ausgewählt'}</dd></div>
            <div><dt>Netzarchitektur</dt><dd>{selectedArchitecture ? selectedArchitecture.label : 'Noch nicht gewählt'}</dd></div>
            <div><dt>Geplante Netzverbindungen</dt><dd>{plannedNetworkConnections}</dd></div>
          </dl>
          {selectedArchitecture && <p className="mono" aria-label="Architekturschema">{selectedArchitecture.diagram}</p>}
          <div className="agent-wizard-progress-grid" aria-label="Folgeschritte und Fortschritt der Erzeugung">
            {SCOPE_GROUP.options.map((item, index) => (
              <div className={`agent-wizard-progress-card ${scope.includes(item.id) ? "selected" : ""} status-empty`} key={item.id}>
                <div>
                  <span className="agent-wizard-progress-number">{index + 1}</span>
                  <strong>{item.label.replace(/^\d+\s+/, "")}</strong>
                  <b>0 %</b>
                </div>
                <progress aria-label={`${item.label.replace(/^\d+\s+/, "")}: 0 Prozent`} max="100" value={0} />
                <small>Noch nicht gestartet{scope.includes(item.id) ? " · im Auftrag" : " · nicht gewählt"}</small>
              </div>
            ))}
          </div>
          <p>Es wurde noch kein Auftrag gestartet. Prüfe die Beschreibung und ergänze offene Angaben.</p>
          {reviewedDocumentEvidence()}
          <p style={{ whiteSpace: 'pre-wrap' }}>{taskText || (taskFiles.length ? `Vollständige Aufgabenquelle: ${primaryFiles.map(file => file.name).join(', ')}` : 'Projektbeschreibung fehlt')}</p>
          {startBlockers.length ? <ul>{startBlockers.map((blocker) => <li key={blocker.text}>
            <span>{blocker.text} </span><button type="button" className="button secondary tiny"
              onClick={() => void navigateQuestionnaireStep(questionnaireSteps.findIndex((item) => item.id === blocker.step))}>Angabe ergänzen</button>
          </li>)}</ul> : <p>Die Pflichtangaben sind vollständig. Mit „Auftrag starten“ übergibst du den Entwurf an den Agenten.</p>}
        </section>
      )}
      {activeStepId === "status" && submittedContext && (
        <section className="agent-wizard-status" aria-label="Statusübersicht des Engineering-Auftrags">
          <div className="agent-wizard-status-summary">
            <div className="agent-wizard-analysis-summary">
              <span className="eyebrow">Erste Analyse</span>
              <strong>{analysisHeading}</strong>
              <div className="agent-wizard-analysis-counts" aria-label="Gefundene Engineering-Objekte">
                {analysisCounts.map((item) => (
                  <span key={item.label} tabIndex={0}>
                    <small>{item.label}</small>
                    <b>{item.value}</b>
                    <em className="agent-wizard-count-popover">{item.detail}</em>
                  </span>
                ))}
              </div>
              <div className="agent-equipment-list" aria-label={hardwareItems.length > 0 ? "Angelegte Geräte" : "Vorgeschlagene Geräte"}>
                {EQUIPMENT_CATEGORIES.map(({ key, label, type }) => (
                  <details key={key}><summary>{label} · {hardwareDetails[key]}</summary>
                    <ul>{displayedHardwareItems.filter((item) => type === "Controller" ? isEngineeringControllerDevice(item.device_type) : item.device_type === type)
                      .sort((a, b) => String(a.name).localeCompare(String(b.name), "de"))
                      .map((item) => <li key={item.id}>{item.name}</li>)}</ul>
                  </details>
                ))}
              </div>
              <div className="agent-wizard-analysis-actions">
                {routingReviewPending && approvableRoutingCount > 0 && (
                  <button className="button primary tiny" disabled={routingReviewBusy} onClick={() => void approveRoutingAndContinue()} type="button">
                    {routingReviewBusy ? "Freigabe läuft ..." : "Freigeben & fortfahren"}
                  </button>
                )}
                <button className="button secondary tiny" disabled={agentPending || supplementBusy} onClick={() => setSupplementOpen((current) => !current)} type="button">
                  Ergänzen
                </button>
              </div>
            </div>
            <div className="agent-wizard-overall">
              <strong>{overallProgress} %</strong>
              <span>Gesamtfortschritt</span>
              <progress aria-label={`Gesamtfortschritt ${overallProgress} Prozent`} max="100" value={overallProgress} />
            </div>
          </div>

          {supplementOpen && (
            <section className="agent-wizard-supplement" aria-label="Engineering-Auftrag ergänzen">
              {submittedContext?.engineering_draft_ref ? <>
                <ProjectDraftEditor projectId={projectId} draftId={submittedContext.engineering_draft_ref.draft_id} onStateChange={setLinkedDraftStatus} />
                <button type="button" className="button primary" disabled={supplementBusy || agentPending || !linkedDraftStatus?.ready
                  || linkedDraftStatus.revision === submittedContext.engineering_draft_ref.revision}
                  onClick={() => void adoptLinkedDraftRevision()}>Gespeicherten Entwurf im Auftrag übernehmen</button>
              </> : <>
              <label>
                <span>Ergänzung zur Analyse</span>
                <textarea
                  autoFocus
                  onChange={(event) => setSupplementText(event.target.value)}
                  placeholder="Fehlende Hardware, Funktionen, Signale oder technische Vorgaben ergänzen ..."
                  rows={3}
                  value={supplementText}
                />
              </label>
              <button className="button primary tiny" disabled={!supplementText.trim() || supplementBusy} onClick={() => void submitSupplement()} type="button">
                {supplementBusy ? "Wird analysiert ..." : "Ergänzung analysieren"}
              </button>
              {submittedContext?.structured_draft_ref && <details><summary>Gemeinsamen Projektentwurf bearbeiten</summary>
                <ProjectDraftEditor projectId={projectId} draftId={submittedContext.structured_draft_ref.draft_id} onStateChange={setLinkedDraftStatus} />
                <button type="button" className="button primary" disabled={supplementBusy || agentPending || !linkedDraftStatus?.ready
                  || linkedDraftStatus.revision === submittedContext.structured_draft_ref.revision}
                  onClick={() => void adoptLinkedDraftRevision()}>Gespeicherten Entwurf im Auftrag übernehmen</button>
              </details>}
              </>}
            </section>
          )}

          <dl className="agent-wizard-context">
            <div><dt>Aktueller Schritt</dt><dd>{currentStatusStep}</dd></div>
            <div><dt>Projektname</dt><dd>{submittedContext.project_name || projectId}</dd></div>
            <div><dt>Parameter</dt><dd>{submittedContext.parameters}</dd></div>
            <div><dt>Arbeitsweise</dt><dd>{submittedContext.process.join(" · ") || "Review-Gate"}</dd></div>
            <div><dt>Lauf-ID</dt><dd className="mono">{submittedContext.run_id}</dd></div>
          </dl>

          <div className="agent-wizard-progress-grid" aria-label="Fortschritt der neun Workflow-Ansichten">
            {statusRows.map((item) => (
              <a
                aria-label={`${item.label} öffnen, Status ${WORKFLOW_DISPLAY_STATUS_LABEL[item.displayStatus]}, ${item.progress} Prozent`}
                className={`agent-wizard-progress-card ${item.selected ? "selected" : ""} status-${item.displayStatus.toLowerCase()}`}
                href={withProjectParam(WORKFLOW_STEP_HREF[item.id], projectId)}
                key={item.id}
                onClick={() => activateEngineeringAgentWizardSession(projectId)}
                title={item.displayStatus === "BLOCKED" ? blockedTitle : `${item.label} öffnen`}
              >
                <div>
                  <span className="agent-wizard-progress-number">{item.position}</span>
                  <strong>{item.label}</strong>
                  <b>{item.progress} %</b>
                </div>
                <progress aria-label={`${item.label}: ${item.progress} Prozent`} max="100" value={item.progress} />
                <small>{item.active ? "Agent arbeitet" : WORKFLOW_DISPLAY_STATUS_LABEL[item.displayStatus]}{item.selected ? " · im Auftrag" : " · nicht gewählt"}</small>
              </a>
            ))}
          </div>

          <section className={`agent-wizard-inline-question ${visibleQuestion ? "required" : ""}`} aria-live="polite">
            {visibleQuestion ? (
              <EngineeringAgentEventCard key={visibleQuestion.id} event={{ type: 'QUESTION', question: visibleQuestion }} projectId={projectId}
                onAnswer={agentPending ? undefined : answer => void answerInlineQuestion(answer)} wizardReview />
            ) : (
              <div>
                <span className="eyebrow">Rückfragen</span>
                <strong>{reviewActionBusy ? "Freigabe wird übernommen" : automaticContinuationPending ? "Auftrag wird fortgesetzt" : modelReviewPending ? "Modellfreigabe ausstehend" : routingReviewPending ? "Routing-Review ausstehend" : workflowReviewPending ? "Freigabe ausstehend" : runPaused ? blockedTitle : "Keine Rückfrage offen"}</strong>
                <small>{modelReviewPending ? runMessage : routingReviewPending
                  ? `${displayedRoutingTotal} Routing-Einträge vorbereitet · ${proposedRoutingCount ? 0 : routingReview.awaitingValidation} noch zu validieren · ${displayedRoutingValid} valide und freigabebereit.`
                  : workflowReviewPending
                    ? runMessage
                  : automaticContinuationPending
                    ? "Die Freigabe ist gespeichert. Der Auftrag wird am nächsten Schritt fortgesetzt."
                  : agentPending
                    ? execution?.state === "RUNNING" ? runMessage : "Der Agent verarbeitet den bestätigten Auftrag."
                    : runPaused
                      ? [
                        execution?.blocking_findings?.length ? "Der Auftrag benötigt bestätigte Angaben. Bearbeite die betroffenen Objekte unten und prüfe den Stand erneut." : runMessage || "Der Lauf wurde beendet, bevor alle ausgewählten Schritte abgeschlossen waren.",
                        documentedDeviationSummary ? `Dokumentiert: ${documentedDeviationSummary}` : "",
                      ].filter(Boolean).join(" ")
                      : currentRunMessages.length || workflowHasProgress
                        ? "Die ausgewählten Arbeitsschritte sind abgeschlossen."
                        : "Der Auftrag wird an den Agenten übergeben."}</small>
                {runPaused && Array.isArray(execution?.blocking_findings) && execution.blocking_findings.length > 0 ? (
                  <WizardPreflightReview findings={execution.blocking_findings} projectId={projectId} disabled={agentPending}
                    onContinue={() => retryPopupRun(false, 'review')} />
                ) : null}
                {preflightWarningsPending ? (
                  <section aria-label="Preflight-Warnungen">
                    <strong>Simulation mit Warnungen</strong>
                    <ul>{preflightWarningSnapshot?.findings.filter(item => item.severity === "WARNING").map((item, index) => (
                      <li key={`${item.code}:${index}`}>{item.message}</li>
                    ))}</ul>
                    <button className="button primary tiny" disabled={!preflightWarningSnapshot || preflightWarningBusy}
                      onClick={() => void approveWarningsAndContinue()} type="button">
                      {preflightWarningBusy ? "Freigabe wird geprüft ..." : "Warnungen freigeben und fortsetzen"}
                    </button>
                  </section>
                ) : runPaused && /Anschlusstechnik.*nicht eindeutig unterstützt/.test(runMessage || '') ? (
                  <button className="button primary tiny" onClick={() => setSupplementOpen(true)} type="button">
                    Anschlüsse ergänzen
                  </button>
                ) : runPaused && /Ein- und ausgeschaltete HMI-Werte|Signale fehlen im Modell/.test(runMessage || '') ? (
                  <div>
                    <p>Die Anzeigeauswahl benötigt einen neuen Modellvorschlag mit getrennten Nachrichten. Deine Ein-/Aus-Auswahl bleibt erhalten.</p>
                    <button className="button primary tiny" onClick={() => setSupplementOpen(true)} type="button">
                      Anzeigeauswahl prüfen und Auftrag ergänzen
                    </button>
                  </div>
                ) : canRetryPopupRun && (
                  <button className="button primary tiny" onClick={() => void retryPopupRun(false)} type="button">
                    Auftrag fortsetzen
                  </button>
                )}
              </div>
            )}
          </section>

          {(execution?.state === "REVIEW_REQUIRED" || execution?.state === "BLOCKED") && <WizardModelReview key={`${runId}:${execution.step}`} onProposalLoaded={setReviewProposal} onReviewBusyChange={setReviewActionBusy} projectId={projectId} runId={runId} />}

          <div
            className="agent-wizard-runtime"
            aria-label={performance ? (performance.host_metrics_available ? "Aktuelle Rechnerauslastung" : "Aktuelle Containerauslastung") : "Laufzeitauslastung wird geladen"}
            title={performance ? `${performance.host_metrics_available ? "Windows-Rechner" : "Simulator-Container"} · Messung ${new Date(performance.sampled_at).toLocaleTimeString("de-DE")}` : undefined}
          >
            <span><small>CPU · {performance ? (performance.host_metrics_available ? "PC" : "Container") : "…"}</small><strong>{performance ? `${performance.cpu_percent} %` : "..."}</strong></span>
            <span><small>RAM · {performance ? (performance.host_metrics_available ? "PC" : "Container") : "…"}</small><strong>{performance ? `${performance.memory_percent} %` : "..."}</strong></span>
            <span><small>GPU · PC</small><strong>{performance?.gpu ? `${performance.gpu.utilization_percent} %` : "nicht verfügbar"}</strong></span>
            <span><small>VRAM · PC</small><strong>{performance?.gpu ? `${performance.gpu.memory_used_mb}/${performance.gpu.memory_total_mb} MB` : "nicht verfügbar"}</strong></span>
            <span><small>Analyse</small><strong>{activeAnalysis}</strong></span>
            <span><small>LLM</small><strong>{activeModel}</strong></span>
          </div>

          {displayedStatusError && <p className="notice error" role="alert">{displayedStatusError}</p>}
          <footer className="agent-wizard-status-footer">
            <small className="agent-wizard-log-status">TXT-Protokolle aktiv: Workflow · Rückfragen · Performance · Fehler</small>
            <div className="agent-wizard-status-actions">
              <button className="button secondary" disabled={cancelBusy} onClick={() => void cancelWizardRun()} type="button">
                {cancelBusy ? "Breche ab..." : "Abbrechen"}
              </button>
              <button className="button primary" disabled={agentPending || routingReviewBusy || supplementBusy || workflowReviewPending || routingReviewPending || modelReviewPending || runPaused || cancelBusy} onClick={() => void finishWizard()} type="button">
                Fertig stellen
              </button>
            </div>
          </footer>
        </section>
      )}
      {phase === "questionnaire" && (
        <div className="agent-questionnaire-nav">
          <button className="button secondary tiny" disabled={effectiveBusy || step === 0} onClick={() => void navigateQuestionnaireStep(Math.max(step - 1, 0))} type="button">
            Zurück
          </button>
          <span>{activeStepId === "project"
              ? !projectReady ? "Projektname fehlt" : taskReady ? "Projekt und Aufgabe bereit" : "Projektbeschreibung fehlt"
            : activeStepId === "equipment"
              ? equipmentReady && equipmentIdentityReady && !unresolvedConnections.length && equipmentOwnershipReady && equipmentClusterValidationReady && communicationSystemReady ? "Sollzahlen, Busse und Controller-Zuordnung bereit" : "Anzahlen, erkannte Geräte, Anschlüsse, Busse und Controller-Zuordnung prüfen"
            : activeStepId === "architecture"
              ? architectureReady ? "Architektur gewählt" : "Auswahl erforderlich"
              : activeGroup
                ? `${selectedFor(activeGroup).length} ausgewählt`
                : parameterMode === "defaults" ? "Defaults ausgewählt" : "Eigene Werte ausgewählt"}</span>
        </div>
      )}
    </section>
  );
}

function toggleSelection(values: string[], optionId: string) {
  return values.includes(optionId) ? values.filter((id) => id !== optionId) : [...values, optionId];
}

function mergeTaskAttachments(current: TaskAttachment[], incoming: TaskAttachment[]) {
  const merged = [...current];
  incoming.forEach((attachment) => {
    const index = merged.findIndex((item) => item.name === attachment.name && item.size === attachment.size && item.source === attachment.source);
    if (index >= 0) {
      merged[index] = attachment;
    } else {
      merged.push(attachment);
    }
  });
  return merged.slice(-MAX_TASK_ATTACHMENTS);
}

async function readTaskAttachment(file: File, source: TaskAttachment["source"], projectId: string, requestSignal: AbortSignal): Promise<TaskAttachment> {
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  const kind = attachmentKind(file, extension);
  const analysisHint = attachmentAnalysisHint(kind, extension, source);
  if (file.size > MAX_CHAT_FILE_BYTES) throw new Error(`${file.name}: Die Quelldatei darf höchstens 5 MB groß sein.`);
  const canReadAsText = ["txt", "md", "csv", "json", "svg"].includes(extension);
  const previewDataUrl = file.type.startsWith("image/") && extension !== "svg" && file.size <= 2 * 1024 * 1024
    ? await readAttachmentPreview(file)
    : undefined;
  if (!canReadAsText) {
    const signal = AbortSignal.any([requestSignal, AbortSignal.timeout(200_000)]);
    const sessionResponse = await requestReviewSession({ signal });
    if (!sessionResponse.ok) throw new Error('Das Einlesen der Quelldatei konnte nicht vorbereitet werden.');
    const session = await sessionResponse.json();
    if (signal.aborted || readActiveProjectId() !== projectId) throw new DOMException('Aborted', 'AbortError');
    const body = new FormData();
    body.append('file', file);
    const response = await fetchReviewMutation('/api/engineering/agent/attachments/wizard-source', {
      method: 'POST', body, signal, headers: { 'X-Project-ID': projectId, 'X-Human-Review': 'confirmed',
        'X-Review-CSRF': session.csrf_token },
    }, { isCurrent: () => readActiveProjectId() === projectId, signal });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(`${file.name}: ${result.error || 'Einlesen fehlgeschlagen.'}`);
    if (result.truncated !== false || typeof result.text !== 'string' || !result.text.trim()
      || !/^[0-9a-f]{64}$/.test(result.original_sha256)) {
      throw new Error(`${file.name}: Die Quellenextraktion ist unvollständig.`);
    }
    return { analysisHint: result.vision_model
      ? `Prüfpflichtige visuelle Transkription (${result.vision_model}). ${analysisHint}` : analysisHint,
    kind, name: file.name, previewDataUrl, size: file.size, source, originalSha256: result.original_sha256,
    visionModel: result.vision_model,
    content: completeWizardDocumentText(result.text) };
  }
  try {
    const content = completeWizardDocumentText(await file.text());
    return {
      analysisHint,
      content,
      kind,
      name: file.name,
      previewDataUrl,
      size: file.size,
      source,
    };
  } catch (error) {
    throw new Error(`${file.name}: ${error instanceof Error ? error.message : 'Die Textdatei konnte nicht vollständig gelesen werden.'}`);
  }
}

function formatTaskAttachment(file: TaskAttachment) {
  const source = file.source === "architecture" ? "Architektur-Evidence" : "Aufgaben-Anlage";
  const base = `- ${source}: ${file.name} (${file.kind}, ${formatFileSize(file.size)})${file.originalSha256 ? ` · SHA-256 ${file.originalSha256}` : ''}`;
  if (!file.content) return `${base}: ${file.analysisHint}`;
  return `${base}: ${file.analysisHint}\n${file.content}`;
}

function attachmentKind(file: File, extension: string) {
  if (file.type) return file.type;
  const knownKinds: Record<string, string> = {
    bmp: "image/bmp",
    csv: "text/csv",
    doc: "application/msword",
    docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    gif: "image/gif",
    jpeg: "image/jpeg",
    jpg: "image/jpeg",
    json: "application/json",
    md: "text/markdown",
    pdf: "application/pdf",
    png: "image/png",
    ppt: "application/vnd.ms-powerpoint",
    pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    svg: "image/svg+xml",
    txt: "text/plain",
    webp: "image/webp",
  };
  return knownKinds[extension] ?? (extension.toUpperCase() || "Datei");
}

function attachmentAnalysisHint(kind: string, extension: string, source: TaskAttachment["source"]) {
  const scope = source === "architecture"
    ? "als Architektur-Evidence fuer Netzvarianten, Cluster, Knoten, Interfaces und Verbindungen auswerten"
    : "als Aufgabenquelle fuer Umfang, Anforderungen und technische Vorgaben auswerten";
  if (kind.startsWith("image/")) {
    return `Bild/Screenshot/Diagramm ${scope}; erkennbare Beschriftungen, Topologie und Gruppierungen beruecksichtigen.`;
  }
  if (/pdf/i.test(kind) || extension === "pdf") {
    return `PDF ${scope}; Diagramme, Tabellen und Begleittext als fachliche Vorgabe behandeln.`;
  }
  if (/presentation|powerpoint/i.test(kind) || ["ppt", "pptx"].includes(extension)) {
    return `PowerPoint ${scope}; Folien, Architektur-Skizzen und Tabellen als fachliche Vorgabe behandeln.`;
  }
  if (/word/i.test(kind) || ["doc", "docx"].includes(extension)) {
    return `Word-Dokument ${scope}; Anforderungen und Tabellen als fachliche Vorgabe behandeln.`;
  }
  return `Textinhalt ${scope}.`;
}

function readAttachmentPreview(file: File) {
  return new Promise<string | undefined>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : undefined);
    reader.onerror = () => resolve(undefined);
    reader.readAsDataURL(file);
  });
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function technologyLabel(id: string, family: string) {
  return family && family.toLowerCase() !== id.replaceAll("_", " ").toLowerCase()
    ? `${family} · ${id}`
    : id.replaceAll("_", " ").toUpperCase();
}

function isCanTechnology(id: string, family: string) {
  const raw = `${id} ${family}`.toLowerCase();
  return /\bcan\b/.test(raw) || raw.includes("can_") || raw.includes("can-") || raw.includes("canfd");
}

type CommunicationSystemInputRow = {
  detail: string;
  id: string;
  label: string;
  recognized: number;
  value: string;
  explicit: boolean;
  conflict: boolean;
  unresolved: boolean;
  conflictValues: string[];
  legacyKeys: string[];
};

function normalizedCommunicationSystem(value: string) {
  const normalized = value
    .toLowerCase()
    .replace(/[_-]+/g, " ")
    .replace(/[^a-z0-9]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const compact = normalized.replace(/\s+/g, "");
  if (compact === "canfd" || compact === "automotivecanfd") return "can fd";
  if (compact === "automotiveethernet") return "ethernet";
  if (compact === "modbustcp") return "modbus tcp";
  if (compact === "opcua") return "opc ua";
  if (compact === "ros2dds") return "ros2 dds";
  return normalized;
}

function communicationSystemSlug(value: string) {
  return normalizedCommunicationSystem(value).replace(/\s+/g, "-") || "system";
}

function communicationAliases(value: string) {
  const base = normalizedCommunicationSystem(value);
  const compact = base.replace(/\s+/g, "");
  const aliases = new Set([base, compact]);
  if (compact === "canfd") aliases.add("can fd");
  if (compact === "can") aliases.add("automotive can");
  if (compact === "lin") aliases.add("automotive lin");
  if (compact === "ethernet") aliases.add("automotive ethernet");
  if (compact === "someip") aliases.add("some ip");
  if (compact === "opcua") aliases.add("opc ua");
  if (compact === "ros2dds") aliases.add("ros2 dds");
  return aliases;
}

function technologyMatchesRecognizedSystem(technology: Technology, recognized: string) {
  const recognizedAliases = communicationAliases(recognized);
  const candidates = [technology.id, technology.family, technologyLabel(technology.id, technology.family)];
  return candidates.some((candidate) => (
    [...communicationAliases(candidate)].some((alias) => recognizedAliases.has(alias))
  ));
}

function communicationSystemInputRows(args: {
  edits: Record<string, string>;
  recognizedSystemCounts: Record<string, number>;
  recognizedSystems: string[];
  selectedTechnologyIds: string[];
  technologies: Technology[];
}): CommunicationSystemInputRow[] {
  const selected = new Set(args.selectedTechnologyIds);
  const technologies = args.technologies.filter(technology => selected.has(technology.id));
  const projected = projectCommunicationEditIdentities(args.edits, args.technologies);
  const recognizedOwners = projectCommunicationEditIdentities(
    Object.fromEntries(args.recognizedSystems.map(system => [`detected:${communicationSystemSlug(system)}`, ''])),
    args.technologies,
  );
  const representedRecognized = new Set<string>();
  const rows: CommunicationSystemInputRow[] = technologies.map(technology => {
    const identity = projected[technology.id];
    const recognizedKeys = new Set(recognizedOwners[technology.id]?.keys ?? []);
    const matches = args.recognizedSystems.filter(system => recognizedKeys.has(`detected:${communicationSystemSlug(system)}`));
    matches.forEach(system => representedRecognized.add(system));
    const recognized = matches.reduce((sum, system) => sum + (args.recognizedSystemCounts[system] ?? 1), 0);
    const keys = identity?.keys ?? [];
    return {
      detail: `${technology.medium} · ${technology.topology}`,
      id: technology.id, label: technologyLabel(technology.id, technology.family), recognized,
      value: identity?.value ?? (identity?.conflict ? '' : String(Math.max(1, recognized))),
      explicit: keys.length > 0, conflict: identity?.conflict ?? false, unresolved: false,
      conflictValues: keys.map(key => args.edits[key]), legacyKeys: keys.filter(key => key.startsWith('detected:')),
    };
  });
  args.recognizedSystems.forEach(system => {
    if (representedRecognized.has(system)) return;
    const id = `detected:${communicationSystemSlug(system)}`;
    const recognized = args.recognizedSystemCounts[system] ?? 1;
    const existing = rows.find(row => row.id === id);
    if (existing) { existing.recognized += recognized; return; }
    rows.push({ detail: 'Aus Aufgaben-/Dateitext erkannt', id, label: system, recognized,
      value: args.edits[id] ?? String(recognized), explicit: Object.hasOwn(args.edits, id),
      conflict: false, unresolved: true, conflictValues: [], legacyKeys: [] });
  });
  const representedKeys = new Set(rows.flatMap(row => [row.id, ...row.legacyKeys]));
  for (const [id, value] of Object.entries(args.edits)) {
    if (representedKeys.has(id)) continue;
    rows.push({ detail: 'Gespeicherte Kommunikation; Zuordnung bitte prüfen', id,
      label: id.startsWith('detected:') ? id.slice('detected:'.length) : id, recognized: 0, value, explicit: true,
      conflict: false, unresolved: true, conflictValues: [], legacyKeys: [] });
  }
  return rows;
}

function plannedNetworkConnectionCount(args: {
  architectureId?: NetworkArchitectureId;
  participantLimits?: Record<string, number>;
  clusterAssignments: EquipmentClusterAssignment[];
  equipmentCounts: EngineeringHardwareCounts;
}) {
  const participantConnections = args.equipmentCounts.ecus + args.equipmentCounts.sensors + args.equipmentCounts.actuators;
  const selectedClusterDevices = args.clusterAssignments
    .filter((assignment) => assignment.selected)
    .reduce((sum, assignment) => sum + Math.max(0, Number(assignment.devices) || 0), 0);
  if (args.architectureId === "hybrid_ai") return Math.max(selectedClusterDevices, participantConnections);
  if (args.architectureId === "gateway_ecu_segments" || args.architectureId === "gateway_segments_hybrid_ai") {
    const ecuSegments = args.clusterAssignments.filter(cluster => cluster.selected).reduce((sum, cluster) => sum + Math.ceil((cluster.tree?.length ?? cluster.counts.ecus ?? 0) / busBranchCapacity(args.participantLimits ?? DEFAULT_BUS_PARTICIPANT_LIMITS, cluster.network_id)), 0);
    return args.equipmentCounts.sensors + args.equipmentCounts.actuators + ecuSegments;
  }
  if (args.architectureId === "sensor_ecu_actuator") return args.equipmentCounts.sensors + args.equipmentCounts.actuators;
  if (args.architectureId === "ecu_gateway") return args.equipmentCounts.sensors + args.equipmentCounts.actuators + args.equipmentCounts.ecus;
  return participantConnections;
}

function scopeMismatchSummaries(value: unknown) {
  if (!value || typeof value !== "object") return [];
  const labels: Record<string, string> = {
    actuators: "Aktoren",
    ecus: "Controller",
    gateways: "Gateways",
    sensors: "Sensoren",
    hardware_nodes: "Hardware-Knoten",
    functions: "Funktionen",
    hardware_interfaces: "Hardware-Interfaces",
    interfaces: "Logische Interfaces",
    messages: "Nachrichten",
    signals: "Signale",
  };
  return Object.entries(value as Record<string, { actual?: number; target?: number }>).flatMap(([key, item]) => {
    const actual = Number(item?.actual);
    const target = Number(item?.target);
    if (!Number.isFinite(actual) || !Number.isFinite(target) || actual === target) return [];
    const missing = Math.max(0, target - actual);
    const surplus = Math.max(0, actual - target);
    const delta = missing > 0 ? `${missing} fehlen` : `${surplus} zu viel`;
    return [`${labels[key] ?? key}: ${actual}/${target}, ${delta}`];
  });
}

function documentedScopeDeviationSummary(value: unknown) {
  if (!value || typeof value !== "object") return "";
  const deviation = (value as Record<string, unknown>).scope_deviation;
  if (!deviation || typeof deviation !== "object") return "";
  const record = deviation as Record<string, unknown>;
  const summary = typeof record.summary === "string" ? record.summary.trim() : "";
  if (summary) return summary;
  const deviations = Array.isArray(record.deviations) ? record.deviations : [];
  return deviations.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const entry = item as Record<string, unknown>;
    const label = String(entry.label ?? entry.key ?? "").trim();
    const actual = Number(entry.actual);
    const target = Number(entry.target);
    if (!label || !Number.isFinite(actual) || !Number.isFinite(target)) return [];
    return [`${label} ${actual}/${target}`];
  }).join("; ");
}

function AgentActivityLog({ entries }: { entries: AgentActivityEntry[] }) {
  return (
    <details className="eng-agent-activity" aria-label="Agent Aktivitätsprotokoll">
      <summary>
        <span>Aktivitätsprotokoll</span>
        <small>{entries.length} Schritte</small>
      </summary>
      <ol>
        {entries.map((entry) => (
          <li className={`activity-${entry.kind}`} key={entry.id}>
            <strong>{entry.title}</strong>
            <span>{entry.detail}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}

function buildAgentActivity(messages: EngineeringAgentUIMessage[], busy: boolean, error?: string): AgentActivityEntry[] {
  const entries: AgentActivityEntry[] = [];
  messages.forEach((message, messageIndex) => {
    if (message.role === "user") {
      const text = textFromParts(message.parts);
      entries.push({
        id: `${message.id}-request`,
        kind: "request",
        title: "Anfrage empfangen",
        detail: text ? trimActivityText(text) : "Benutzeranfrage wurde an den Engineering-Agenten gesendet.",
      });
      if (text) {
        const goal = inferAgentGoal(text);
        entries.push({
          id: `${message.id}-goal`,
          kind: "goal",
          title: "Ziel erkannt",
          detail: goal,
        });
        entries.push({
          id: `${message.id}-assumption`,
          kind: "assumption",
          title: "Arbeitsannahme",
          detail: inferAgentAssumption(text, goal),
        });
      }
      return;
    }

    message.parts.forEach((part, partIndex) => {
      if (part.type === "text") {
        const text = trimActivityText(part.text);
        if (text) entries.push({ id: `${message.id}-answer-${partIndex}`, kind: "answer", title: "Antwort formuliert", detail: text });
        return;
      }
      if (part.type.startsWith("tool-")) {
        const toolPart = part as { type: string; state: string; input?: unknown; output?: unknown; errorText?: string };
        const detail = toolActivityDetail(toolPart);
        entries.push({
          id: `${message.id}-tool-${partIndex}`,
          kind: toolPart.state === "output-error" ? "error" : "tool",
          title: toolLabel(toolPart.type),
          detail: `${toolPurpose(toolPart.type)} ${detail}`,
        });
        if (toolPart.state === "output-available") {
          entries.push({
            id: `${message.id}-decision-${partIndex}`,
            kind: "decision",
            title: "Ergebnis bewertet",
            detail: toolOutcomeDecision(toolPart.type, toolPart.output),
          });
        }
      }
    });

    if (message.parts.length === 0) {
      entries.push({ id: `${message.id}-empty-${messageIndex}`, kind: "status", title: "Agent gestartet", detail: "Der Agent bereitet die Antwort vor." });
    }
  });
  if (busy) entries.push({ id: "current-status", kind: "status", title: "In Arbeit", detail: "Der Agent liest Kontext, ruft Werkzeuge auf oder formuliert die Antwort." });
  if (error) entries.push({ id: "current-error", kind: "error", title: "Fehler", detail: error });
  return entries.slice(-18);
}

function historicalToolResultKeys(messages: EngineeringAgentUIMessage[]) {
  const keys = new Set<string>();
  messages.forEach((message) => {
    message.parts.forEach((part, index) => {
      if (!part.type.startsWith("tool-")) return;
      const toolPart = part as { state: string; toolCallId?: string };
      if (toolPart.state !== "output-available") return;
      keys.add(toolPart.toolCallId ?? `${message.id}:${index}`);
    });
  });
  return keys;
}

function findPendingConfirmation(messages: EngineeringAgentUIMessage[]) {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index];
    if (message.role === "user") return null;
    if (message.role !== "assistant") continue;
    const text = textFromParts(message.parts);
    if (inspectAgentText(text).blocked) {
      return { messageId: message.id, proposalCount: 0, recovery: true };
    }
    let proposalCount = 0;
    let routingProposalCount = 0;
    let routingDraftCount = 0;
    let approvedInMessage = false;
    for (const part of message.parts) {
      if (!part.type.startsWith("tool-")) continue;
      const toolPart = part as { type: string; state: string; output?: unknown };
      if (toolPart.state !== "output-available") continue;
      if (toolPart.type.includes("approveEngineeringProposal") || toolPart.type.includes("approveAllValidEngineeringProposals")) {
        approvedInMessage = true;
      }
      if (toolPart.type === "tool-proposeEngineeringObject" || toolPart.type === "tool-proposeEngineeringRelation") {
        const output = toolPart.output && typeof toolPart.output === "object"
          ? toolPart.output as Record<string, unknown>
          : {};
        const canonicalObjects = Array.isArray(output.canonical_objects) ? output.canonical_objects : [];
        const proposal = output.proposal && typeof output.proposal === "object"
          ? output.proposal as Record<string, unknown>
          : {};
        if (!canonicalObjects.length && proposal.status !== "APPROVED") proposalCount += 1;
      }
      if (toolPart.type === "tool-inspectEngineeringProposals" && toolPart.output && typeof toolPart.output === "object") {
        const items = (toolPart.output as { items?: unknown[] }).items ?? [];
        proposalCount += items.filter((item) => {
          if (!item || typeof item !== "object") return false;
          return !["APPROVED", "REJECTED", "SUPERSEDED"].includes(
            String((item as Record<string, unknown>).status ?? ""),
          );
        }).length;
      }
      if (toolPart.type === "tool-create_route_proposal" && toolPart.output && typeof toolPart.output === "object") {
        const output = toolPart.output as Record<string, unknown>;
        if (output.routing_table_populated === true) {
          routingDraftCount += Number(output.draft_route_count ?? output.accepted_route_count ?? output.route_count ?? 0);
        } else if (output.ready_for_review === true) {
          routingProposalCount += Number(output.proposal_count ?? 1);
        }
      }
    }
    if (approvedInMessage) return null;
    if (routingDraftCount > 0) {
      return { messageId: message.id, proposalCount: routingDraftCount, routingReview: true, routingDrafts: true };
    }
    if (routingProposalCount > 0) {
      return { messageId: message.id, proposalCount: routingProposalCount, routingReview: true };
    }
    if (proposalCount > 0) return { messageId: message.id, proposalCount };
    const normalizedText = text.toLowerCase();
    if (normalizedText.includes("bitte bestätigen") || normalizedText.includes("soll ich") || normalizedText.includes("möchtest du")) {
      return { messageId: message.id, proposalCount: 0 };
    }
  }
  return null;
}

function textFromParts(parts: EngineeringAgentUIMessage["parts"]) {
  return parts.filter((part) => part.type === "text").map((part) => part.text).join(" ");
}

function agentErrorText(value: string) {
  if (/11434|ollama|lokale ai-dienst/i.test(value)) return "Der lokale AI-Dienst ist vorübergehend nicht erreichbar.";
  if (/database|datenbank|pooltimeout|psycopg/i.test(value)) return "Die Engineering-Datenbank ist vorübergehend nicht erreichbar.";
  if (/timeout|zeitlimit/i.test(value)) return "Die Agentenanfrage hat ihr Zeitlimit überschritten.";
  return value.trim() || "Der Agent konnte nicht antworten.";
}

function AgentFeedbackControls({
  messageId,
  projectId,
  prompt,
  response,
}: {
  messageId: string;
  projectId: string;
  prompt: string;
  response: string;
}) {
  const [mode, setMode] = useState<"idle" | "incorrect" | "saved">("idle");
  const [correction, setCorrection] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedbackError, setFeedbackError] = useState("");

  async function save(rating: "helpful" | "incorrect") {
    setBusy(true);
    setFeedbackError("");
    try {
      const result = await fetch("/api/agent/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Project-ID": projectId },
        body: JSON.stringify({ messageId, prompt, response, rating, correction }),
      });
      if (!result.ok) throw new Error("Feedback konnte nicht gespeichert werden.");
      setMode("saved");
    } catch (error) {
      setFeedbackError(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  if (mode === "saved") return <small className="eng-agent-feedback-saved">Feedback gespeichert und lokal gelernt.</small>;

  return (
    <div className="eng-agent-feedback">
      {mode === "idle" ? (
        <>
          <span>Antwort bewerten</span>
          <button className="button secondary tiny" disabled={busy} onClick={() => void save("helpful")} type="button">Hilfreich</button>
          <button className="button secondary tiny" disabled={busy} onClick={() => setMode("incorrect")} type="button">Falsch</button>
        </>
      ) : (
        <>
          <input
            aria-label="Korrektur für den Agenten"
            onChange={(event) => setCorrection(event.target.value)}
            placeholder="Korrektur"
            value={correction}
          />
          <button className="button secondary tiny" disabled={busy} onClick={() => void save("incorrect")} type="button">Speichern</button>
        </>
      )}
      {feedbackError && <small className="notice error">{feedbackError}</small>}
    </div>
  );
}

function latestUserRequestBefore(messages: EngineeringAgentUIMessage[], messageId: string) {
  const confirmationIndex = messages.findIndex((message) => message.id === messageId);
  const end = confirmationIndex >= 0 ? confirmationIndex : messages.length;
  for (let index = end - 1; index >= 0; index -= 1) {
    const message = messages[index];
    if (message.role !== "user") continue;
    const text = textFromParts(message.parts).trim();
    if (text) return text;
  }
  return "";
}

function isInlineConfirmation(text: string) {
  return /^(?:ok|okay|passt|das passt|so passt|passt so|ja|jawohl|bitte|mach das|mach es|erstelle dies|erstelle das|leg das an|lege das an|lege dies an|umsetzen|anwenden|freigeben|uebernehmen|übernehmen|jetzt uebernehmen|jetzt übernehmen|so uebernehmen|so übernehmen)(?:[.! ]*)$/i.test(text.trim());
}

function buildInlineConfirmationPrompt(text: string, messages: EngineeringAgentUIMessage[]) {
  const latestAssistant = [...messages].reverse().find((message) => message.role === "assistant");
  const originalRequest = latestAssistant ? latestUserRequestBefore(messages, latestAssistant.id) : "";
  return [
    `Der Nutzer bestaetigt die vorherige Analyse mit: ${text}`,
    originalRequest ? `Vorheriger Auftrag: ${originalRequest}` : "Der vorherige Auftrag steht im Agentenverlauf.",
    "Arbeite jetzt an der Loesung im aktuellen Simulatorprojekt. Lies den aktuellen Workflow- und Engineering-Kontext, uebernimm ableitbare Modell-, Routing-, Parameter- oder Workflow-Aenderungen mit den bereitgestellten Simulator-Tools, validiere danach erneut und melde registrierte Ergebnisse. Wenn aus dem Verlauf keine belastbare umsetzbare Aenderung ableitbar ist, benenne genau diesen Blocker knapp.",
    "Starte keinen neuen Task.",
  ].join("\n\n");
}

function hasCompactEngineeringResult(parts: EngineeringAgentUIMessage["parts"]) {
  return parts.some((part) => (
    part.type === "tool-createEngineeringChain"
    || part.type === "tool-createEngineeringModelFromSpecification"
    || part.type === "tool-createRoutableEngineeringPair"
    || part.type === "tool-proposeEngineeringObject"
    || part.type === "tool-proposeEngineeringRelation"
  ));
}

function canonicalObjectsFromToolOutput(output: unknown) {
  if (!output || typeof output !== "object") return [];
  const items = (output as { canonical_objects?: unknown[] }).canonical_objects;
  if (!Array.isArray(items)) return [];
  const resources = new Set<EngineeringResource | "relations">([
    "hardware-nodes",
    "functions",
    "interfaces",
    "messages",
    "signals",
    "relations",
  ]);
  const canonicalObjects = items.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const value = item as Record<string, unknown>;
    const resource = String(value.resource ?? "") as EngineeringResource | "relations";
    const id = String(value.id ?? "");
    if (!resources.has(resource) || !id) return [];
    return [{ resource, id, name: String(value.name ?? "Engineering-Objekt") }];
  });
  return [...new Map(canonicalObjects.map((item) => [`${item.resource}:${item.id}`, item])).values()];
}

function trimActivityText(text: string) {
  const normalized = text.replace(/\s+/g, " ").trim();
  return normalized.length > 150 ? `${normalized.slice(0, 147)}...` : normalized;
}

function toolLabel(type: string) {
  const name = type.replace("tool-", "");
  const labels: Record<string, string> = {
    listEngineeringObjects: "Engineering-Objekte gelesen",
    listEngineeringRelations: "Engineering-Relationen gelesen",
    createEngineeringChain: "Engineering-Kette registriert",
    createEngineeringModelFromSpecification: "Spezifikation ins Engineering-Modell übernommen",
    createEngineeringSignalsBatch: "Signal-Batch registriert",
    createRoutableEngineeringPair: "Routing-Paket registriert",
    proposeEngineeringObject: "Engineering-Objekt registriert",
    proposeEngineeringRelation: "Engineering-Relation registriert",
    inspectEngineeringProposals: "Engineering-Vorschläge gelesen",
    validateEngineeringProposal: "Engineering-Vorschlag validiert",
    approveEngineeringProposal: "Engineering-Vorschlag übernommen",
    approveAllValidEngineeringProposals: "Valide Vorschläge übernommen",
    inspectRoutingTable: "Routing-Tabelle geprüft",
    inspectRoute: "Route inspiziert",
    createRouteProposal: "Routingvorschlag erzeugt",
    validateRoutingTable: "Routing-Tabelle validiert",
    validateRoute: "Route validiert",
    inspectRoutePath: "Routingpfad geprüft",
    inspectRouteEvidence: "Nachweise geprüft",
    inspectWorkflow: "Workflow-Status gelesen",
    inspectCapacity: "Kapazität geprüft",
    inspectPreflight: "Preflight geprüft",
    inspectTopology: "Topologie gelesen",
    inspectNetwork: "Netzwerk geprüft",
  };
  return labels[name] ?? name.replaceAll("_", " ");
}

function inferAgentGoal(text: string) {
  const lower = text.toLowerCase();
  if (lower.includes("routing") || lower.includes("route") || lower.includes("pfad")) return "Routing-Kontext prüfen und eine fachlich valide Kommunikationsroute oder Diagnose liefern.";
  if (lower.includes("hardware") || lower.includes("knoten") || lower.includes("ecu") || lower.includes("sensor")) return "Engineering-Hardware im aktiven Projekt lesen und verständlich zusammenfassen.";
  if (lower.includes("interface") || lower.includes("schnittstelle") || lower.includes("can") || lower.includes("ethernet")) return "Schnittstellen und Bus-Technik im Engineering-Modell prüfen.";
  if (lower.includes("valid") || lower.includes("fehler") || lower.includes("konflikt") || lower.includes("preflight")) return "Technische Befunde finden, Ursache benennen und nächste Reparaturentscheidung ableiten.";
  if (lower.includes("kapaz") || lower.includes("latenz") || lower.includes("jitter") || lower.includes("timing")) return "Capacity- und Timing-Daten auswerten und Engpässe erklären.";
  if (lower.includes("vorschlag") || lower.includes("erstelle") || lower.includes("schlage")) return "Engineering-Inhalte mit Auditspur erzeugen und zur menschlichen Freigabe vorlegen.";
  return "Nutzerfrage im aktiven Projektkontext beantworten und dafür benötigte Engineering-Daten lesen.";
}

function inferAgentAssumption(text: string, goal: string) {
  const lower = text.toLowerCase();
  if (goal.includes("Proposal") || lower.includes("neu") || lower.includes("erstelle") || lower.includes("schlage")) {
    return "Neue Engineering-Inhalte werden als Vorschlag geprüft und nach deiner Freigabe ins Modell übernommen.";
  }
  if (lower.includes("aktuell") || lower.includes("jetzt") || lower.includes("status")) {
    return "Der Agent nutzt den aktiven Projekt- und Workflow-Kontext als maßgebliche Quelle.";
  }
  if (lower.includes("warum") || lower.includes("fehler") || lower.includes("konflikt")) {
    return "Der Agent soll zuerst vorhandene Befunde und Nachweise lesen, bevor er eine Ursache behauptet.";
  }
  return "Bestehende Projektobjekte haben Vorrang vor Vermutungen; fehlende IDs sollen über Lese-Tools gesucht werden.";
}

function toolPurpose(type: string) {
  const name = type.replace("tool-", "");
  const purposes: Record<string, string> = {
    inspect_workflow: "Warum: aktiven Workflow, Projekt und Selektion feststellen.",
    listEngineeringObjects: "Warum: vorhandene Modellobjekte prüfen, bevor neue Vorschläge entstehen.",
    listEngineeringRelations: "Warum: Beziehungen im Engineering-Graphen nachvollziehen.",
    createEngineeringChain: "Warum: die vollständige Elternkette bis zum Signal in einem konsistenten Lauf registrieren.",
    createEngineeringSignalsBatch: "Warum: eine große, bestätigte Signalmenge deterministisch, kollisionsfrei und mit gemeinsamer Auditspur registrieren.",
    createRoutableEngineeringPair: "Warum: Producer, Consumer, Payload und Routingvorschlag in einem konsistenten Lauf registrieren.",
    proposeEngineeringObject: "Warum: neues Objekt auditieren, validieren und kanonisch registrieren.",
    proposeEngineeringRelation: "Warum: neue Beziehung auditieren, validieren und kanonisch registrieren.",
    inspectEngineeringProposals: "Warum: offene Vorschläge für die Übernahme ins Modell prüfen.",
    validateEngineeringProposal: "Warum: Vorschlag technisch prüfen, bevor echte Objekte angelegt werden.",
    approveEngineeringProposal: "Warum: bestätigten Vorschlag ins kanonische Modell übernehmen.",
    approveAllValidEngineeringProposals: "Warum: bestätigte valide Vorschläge gesammelt ins Modell übernehmen.",
    inspect_routing_table: "Warum: Routen, Status und Konflikte als Grundlage lesen.",
    inspect_route: "Warum: Details der ausgewählten Route prüfen.",
    validate_route: "Warum: technische Konsistenz der Route bewerten.",
    validate_routing_table: "Warum: Routing-Tabelle gesamthaft auf Befunde prüfen.",
    inspect_route_path: "Warum: physischen/logischen Pfad und Nachweise prüfen.",
    show_route_evidence: "Warum: technische Evidenz für die Route sichtbar machen.",
    create_route_proposal: "Warum: Routingänderung als Proposal erzeugen, nicht direkt freigeben.",
    inspect_capacity_timing: "Warum: Last, Latenz und Timing aus dem berechneten Snapshot lesen.",
    inspect_preflight: "Warum: Preflight-Befunde vor Simulation prüfen.",
    inspect_intelligence: "Warum: deterministische Systembewertung und Empfehlungen lesen.",
  };
  return purposes[name] ?? "Warum: benötigten Projektkontext lesen oder einen prüfbaren Vorschlag erzeugen.";
}

function toolOutcomeDecision(type: string, output: unknown) {
  if (!output || typeof output !== "object") return "Ergebnis ist unstrukturiert; der Agent muss es vorsichtig zusammenfassen.";
  const value = output as Record<string, unknown>;
  if (value.blocked === true) {
    return `Schritt ist blockiert: ${String(value.reason ?? "Voraussetzungen fehlen.")}`;
  }
  if (Array.isArray(value.canonical_objects)) {
    return `${value.canonical_objects.length} Engineering-${value.canonical_objects.length === 1 ? "Eintrag wurde" : "Einträge wurden"} kanonisch registriert.`;
  }
  if (typeof value.valid === "boolean") {
    return value.valid ? "Validierung bestanden; Freigabe oder nächster Workflow-Schritt ist möglich." : "Validierung hat Befunde; Ursache und Reparaturschritt müssen benannt werden.";
  }
  if (typeof value.count === "number") {
    return value.count > 0 ? "Datenbasis vorhanden; der Agent kann darauf weiterarbeiten." : "Keine Treffer; der Agent sollte fehlende Angaben erfragen oder breiter suchen.";
  }
  if (type.includes("approve") && Array.isArray(value.items)) {
    return `${value.items.length} Vorschlag/Vorschläge wurden ins Modell übernommen.`;
  }
  if (Array.isArray(value.items)) {
    return value.items.length > 0 ? "Objekte gefunden; Auswahl oder Zusammenfassung kann erfolgen." : "Keine Objekte gefunden; Annahmen müssen vermieden werden.";
  }
  if (value.proposal || value.proposal_id) return "Proposal-Auditspur wurde gespeichert; der Registrierungsstatus muss aus dem Ergebnis gelesen werden.";
  if (typeof value.status === "string") return `Status '${value.status}' gelesen; nächste Antwort muss diesen Status berücksichtigen.`;
  const name = type.replace("tool-", "");
  if (name.includes("inspect")) return "Kontext wurde gelesen; der Agent sollte daraus eine konkrete Aussage ableiten.";
  return "Werkzeuglauf abgeschlossen; der Agent entscheidet daraus den nächsten Schritt.";
}

function toolActivityDetail(part: { state: string; input?: unknown; output?: unknown; errorText?: string }) {
  if (part.state === "input-streaming" || part.state === "input-available") return `läuft${summarizeToolInput(part.input)}`;
  if (part.state === "output-available") return summarizeToolOutput(part.output);
  if (part.state === "output-error") return part.errorText ?? "Werkzeugaufruf fehlgeschlagen.";
  return `Status: ${part.state}.`;
}

function summarizeToolInput(input: unknown) {
  if (!input || typeof input !== "object") return ".";
  const value = input as Record<string, unknown>;
  const hints = [
    typeof value.resource === "string" ? value.resource : "",
    typeof value.route_id === "string" ? `Route ${value.route_id}` : "",
    typeof value.section === "string" ? value.section : "",
    typeof value.query === "string" ? trimActivityText(value.query) : "",
  ].filter(Boolean);
  return hints.length ? `: ${hints.join(" · ")}.` : ".";
}

function WizardModelReview({ onProposalLoaded, onReviewBusyChange, projectId, runId }: { onProposalLoaded?: (proposal: EngineeringProposal) => void; onReviewBusyChange?: (busy: boolean) => void; projectId: string; runId: string }) {
  const [proposal, setProposal] = useState<EngineeringProposal | null>(null);
  const proposalRef = useRef<EngineeringProposal | undefined>(undefined);
  const [error, setError] = useState("");
  const revisionRef = useRef('');
  const [reviewBusy, setReviewBusy] = useState(false);
  const proposalChanged = useCallback((value: EngineeringProposal) => { proposalRef.current = value; setProposal(value); onProposalLoaded?.(value); }, [onProposalLoaded]);
  const busyChanged = useCallback((value: boolean) => { setReviewBusy(value); onReviewBusyChange?.(value); }, [onReviewBusyChange]);
  useEffect(() => {
    if (reviewBusy) return;
    const controller = new AbortController();
    let refreshing = false;
    const refresh = async () => {
      if (refreshing) return;
      refreshing = true;
      try {
        const conversation = await readConversation(projectId, controller.signal);
        if (!wizardConversationMatches(conversation.data, runId)) throw new Error('Der gespeicherte Vorschlag gehört zu einem anderen Auftrag.');
        if (!conversation.data.active_proposal) { proposalRef.current = undefined; setProposal(null); setError(''); return; }
        const value = await loadWizardProposal(conversation.data.active_proposal, projectId,
          proposalRef.current, controller.signal);
        if (controller.signal.aborted) return;
        proposalRef.current = value;
        const signature = JSON.stringify([value.proposal_id, value.revision, value.status, value.validation_result]);
        if (revisionRef.current !== signature) {
          revisionRef.current = signature;
          setProposal(value);
          onProposalLoaded?.(value);
        }
        setError('');
      } catch (cause) {
        if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Vorschlag konnte nicht geladen werden.');
      } finally { refreshing = false; }
    };
    void refresh();
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') void refresh(); }, 5000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [onProposalLoaded, projectId, runId, reviewBusy]);
  if (error) return <p role="alert">{error}</p>;
  return proposal ? <EngineeringAgentEventCard key={`${proposal.proposal_id}:${proposal.revision}`} event={{ type: "APPROVAL", proposal }} projectId={projectId} wizardReview onProposalChange={proposalChanged} onReviewBusyChange={busyChanged} /> : null;
}

function canonicalWizardDomain(value: string) {
  const compact = value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (compact === "robotics") return "robotics_ros";
  if (compact === "building") return "building_automation";
  return compact;
}

function MessagePart({
  hideText = false,
  part,
  projectId,
  richText = false,
  onAnswer,
  onRetry,
  onStartCapability,
}: {
  hideText?: boolean;
  part: EngineeringAgentUIMessage["parts"][number];
  projectId: string;
  richText?: boolean;
  onAnswer?: (answer: AgentInput) => void;
  onRetry?: () => void;
  onStartCapability?: (prompt: string) => void;
}) {
  const runtimePart = part as unknown as {
    errorText?: string;
    input?: unknown;
    output?: unknown;
    state?: string;
    toolName?: string;
    type: string;
  };
  if (part.type === "text") {
    const text = inspectAgentText(part.text).displayText;
    if (hideText || !text) return null;
    return richText ? <AgentMessageText text={text} /> : <p className="eng-agent-text">{text}</p>;
  }
  if (part.type === "data-engineering") {
    return <EngineeringAgentEventCard event={part.data} projectId={projectId} onAnswer={onAnswer} onRetry={onRetry} onStartCapability={onStartCapability} />;
  }
  if (part.type === 'data-attachment') {
    return <details className="eng-agent-attachment-source"><summary>Dokument: {part.data.name}{part.data.truncated ? ' · Auszug' : ''}</summary><pre>{part.data.text}</pre></details>;
  }

  if (part.type === "tool-listEngineeringObjects" || part.type === "tool-listEngineeringRelations") {
    return null;
  }

  if (part.type === "tool-proposeEngineeringObject") {
    return <ObjectStatusRow part={part} />;
  }

  if (part.type === "tool-createEngineeringChain" || part.type === "tool-createRoutableEngineeringPair") {
    return <EngineeringChainStatusRows part={part} />;
  }

  if (part.type === "tool-proposeEngineeringRelation") {
    return <ToolCallCard details={false} label="Relation modelliert" part={part} projectId={projectId} />;
  }

  if (
    (runtimePart.type === "tool-createEngineeringSignalsBatch"
      || (runtimePart.type === "dynamic-tool" && runtimePart.toolName === "createEngineeringSignalsBatch"))
  ) {
    if (runtimePart.state === "output-available") {
      const output = runtimePart.output && typeof runtimePart.output === "object"
        ? runtimePart.output as Record<string, unknown>
        : {};
      const workloadId = String(output.workload_id ?? "");
      if (workloadId) return <WorkloadProgress initial={output} projectId={projectId} workloadId={workloadId} />;
    }
    return <ToolCallCard label="Signal-Workload" part={runtimePart as { state: string; input?: unknown; output?: unknown; errorText?: string }} projectId={projectId} />;
  }

  if (
    part.type === "tool-inspectEngineeringProposals"
    || part.type === "tool-validateEngineeringProposal"
    || part.type === "tool-approveEngineeringProposal"
    || part.type === "tool-approveAllValidEngineeringProposals"
  ) {
    return null;
  }

  if (part.type.startsWith("tool-")) {
    return <ToolCallCard
      label={`Routing · ${part.type.replace("tool-", "").replaceAll("_", " ")}`}
      part={part as { state: string; input?: unknown; output?: unknown; errorText?: string }}
      projectId={projectId}
    />;
  }

  return null;
}

function AgentMessageText({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);
  const blocks: ReactNode[] = [];
  let bulletItems: { key: string; text: string }[] = [];

  function flushBullets() {
    if (!bulletItems.length) return;
    blocks.push(
      <ul className="eng-agent-list" key={`list-${blocks.length}`}>
        {bulletItems.map((item) => <li key={item.key}>{renderInlineMarkup(item.text)}</li>)}
      </ul>,
    );
    bulletItems = [];
  }

  lines.forEach((line, index) => {
    const trimmed = line.trim();
    if (!trimmed) {
      flushBullets();
      return;
    }

    const structuredLine = parseAgentStructuredLine(trimmed);
    if (structuredLine) {
      flushBullets();
      blocks.push(
        <AgentStructuredLine
          key={`structured-${index}`}
          label={structuredLine.label}
          raw={structuredLine.raw}
          value={structuredLine.value}
        />,
      );
      return;
    }

    const factLine = parseAgentFactLine(trimmed);
    if (factLine) {
      flushBullets();
      blocks.push(
        <div className="eng-agent-fact-line" key={`fact-${index}`}>
          <span>{factLine.label}</span>
          <strong>{renderInlineMarkup(factLine.value)}</strong>
        </div>,
      );
      return;
    }

    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    if (bullet) {
      bulletItems.push({ key: `bullet-${index}`, text: bullet[1] });
      return;
    }

    flushBullets();
    blocks.push(<p key={`paragraph-${index}`}>{renderInlineMarkup(trimmed)}</p>);
  });

  flushBullets();
  return <div className="eng-agent-text">{blocks}</div>;
}

function parseAgentStructuredLine(line: string) {
  const normalized = normalizeAgentLinePrefix(line);
  const match = normalized.match(/^([^:]{2,44}):\s*([\[{].*[\]}])$/);
  if (!match) return null;
  try {
    return {
      label: cleanAgentLabel(match[1]),
      raw: match[2],
      value: JSON.parse(match[2]) as unknown,
    };
  } catch {
    return null;
  }
}

function parseAgentFactLine(line: string) {
  const normalized = normalizeAgentLinePrefix(line);
  const match = normalized.match(/^([^:]{2,34}):\s*(.+)$/);
  if (!match) return null;
  const label = cleanAgentLabel(match[1]);
  const value = match[2].replace(/^\*\*|\*\*$/g, "").trim();
  if (!label || !value || value.startsWith("{") || value.startsWith("[")) return null;
  return { label, value };
}

function normalizeAgentLinePrefix(line: string) {
  return line.replace(/^[-*]\s+/, "").replace(/^\*\*|\*\*$/g, "").trim();
}

function cleanAgentLabel(value: string) {
  return value.replace(/\*\*/g, "").trim();
}

function AgentStructuredLine({ label, value }: { label: string; raw: string; value: unknown }) {
  return <EngineeringValueDetails title={`${label} · ${summarizeStructuredAgentValue(value)}`} value={value} />;
}

function summarizeStructuredAgentValue(value: unknown) {
  if (Array.isArray(value)) return `${value.length} ${value.length === 1 ? "Eintrag" : "Einträge"}`;
  if (value && typeof value === "object") {
    const keys = Object.keys(value as Record<string, unknown>);
    return `${keys.length} ${keys.length === 1 ? "Feld" : "Felder"}`;
  }
  return "Details";
}

function renderInlineMarkup(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    return <span key={index}>{part}</span>;
  });
}

function ToolCallCard({
  details = true,
  label,
  part,
  projectId,
}: {
  details?: boolean;
  label: string;
  part: { state: string; input?: unknown; output?: unknown; errorText?: string };
  projectId: string;
}) {
  const outputSummary = part.state === "output-available" ? summarizeToolOutput(part.output) : "";
  return (
    <div className="eng-agent-tool">
      <span className="tag">{label}</span>
      {(part.state === "input-streaming" || part.state === "input-available") && (
        <span className="muted"> läuft …</span>
      )}
      {part.state === "output-available" && (
        <>
          <p className="eng-agent-tool-summary">{outputSummary}</p>
          {details && (
            <details className="eng-agent-tool-details">
              <summary>Details</summary>
              <AgentToolResult output={part.output} />
            </details>
          )}
          <IntelligenceActionButtons output={part.output} projectId={projectId} />
        </>
      )}
      {part.state === "output-error" && <span className="notice error">{part.errorText}</span>}
    </div>
  );
}

type IntelligenceActionSuggestion = {
  href?: string;
  id: string;
  kind: "navigate" | "create_optimization_proposal";
  label: string;
  proposal?: Record<string, unknown>;
};

function intelligenceActionSuggestions(output: unknown): IntelligenceActionSuggestion[] {
  if (!output || typeof output !== "object") return [];
  const candidates = (output as { action_suggestions?: unknown }).action_suggestions;
  if (!Array.isArray(candidates)) return [];
  return candidates.flatMap((candidate) => {
    if (!candidate || typeof candidate !== "object") return [];
    const value = candidate as Record<string, unknown>;
    const id = String(value.id ?? "");
    const label = String(value.label ?? "");
    const kind = String(value.kind ?? "");
    if (!id || !label || !["navigate", "create_optimization_proposal"].includes(kind)) return [];
    const href = typeof value.href === "string" && value.href.startsWith("/") ? value.href : undefined;
    const proposal = value.proposal && typeof value.proposal === "object"
      ? value.proposal as Record<string, unknown>
      : undefined;
    if (kind === "navigate" && !href) return [];
    if (kind === "create_optimization_proposal" && !proposal) return [];
    return [{ id, label, kind: kind as IntelligenceActionSuggestion["kind"], href, proposal }];
  });
}

function IntelligenceActionButtons({ output, projectId }: { output: unknown; projectId: string }) {
  const actions = intelligenceActionSuggestions(output);
  const [busyAction, setBusyAction] = useState("");
  const [result, setResult] = useState("");
  const [actionError, setActionError] = useState("");

  if (!actions.length) return null;

  async function run(action: IntelligenceActionSuggestion) {
    if (action.kind === "navigate" && action.href) {
      window.location.assign(withProjectParam(action.href, projectId));
      return;
    }
    if (!action.proposal) return;
    setBusyAction(action.id);
    setResult("");
    setActionError("");
    try {
      const proposal = await createOptimizationProposal(
        action.proposal as unknown as IntelligenceRecommendation,
        projectId,
      );
      setResult(`Proposal ${proposal.proposal_id} wurde zur Human-Review angelegt.`);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Proposal konnte nicht angelegt werden.");
    } finally {
      setBusyAction("");
    }
  }

  return (
    <div className="eng-agent-actions">
      {actions.map((action) => (
        <button
          className={action.kind === "create_optimization_proposal" ? "button primary tiny" : "button secondary tiny"}
          disabled={Boolean(busyAction)}
          key={action.id}
          onClick={() => void run(action)}
          type="button"
        >
          {busyAction === action.id ? "Wird angelegt ..." : action.label}
        </button>
      ))}
      {result && <small className="notice success" role="status">{result}</small>}
      {actionError && <small className="notice error" role="alert">{actionError}</small>}
    </div>
  );
}

function ObjectStatusRow({
  part,
}: {
  part: { state: string; input?: unknown; output?: unknown; errorText?: string };
}) {
  const input = part.input && typeof part.input === "object" ? part.input as Record<string, unknown> : {};
  const output = part.output && typeof part.output === "object" ? part.output as Record<string, unknown> : {};
  const proposal = output.proposal && typeof output.proposal === "object"
    ? output.proposal as Record<string, unknown>
    : {};
  const proposedObjects = Array.isArray(proposal.proposed_objects) ? proposal.proposed_objects : [];
  const proposedObject = proposedObjects.find((item) => item && typeof item === "object") as Record<string, unknown> | undefined;
  const name = String(proposedObject?.name ?? input.name ?? "Engineering-Objekt");
  const canonicalObjects = canonicalObjectsFromToolOutput(part.output);
  const statuses = part.state === "output-error"
    ? ["Fehler"]
    : part.state === "output-available"
      ? canonicalObjects.length
        ? ["gefunden", "modelliert", "registriert"]
        : ["gefunden", "modelliert", "Registrierung offen"]
      : ["gefunden", "wird modelliert"];

  return (
    <div className={`eng-agent-object-status ${part.state === "output-error" ? "error" : ""}`}>
      <strong>{name}</strong>
      <span>{statuses.join(" · ")}</span>
      {part.state === "output-error" && <small>{part.errorText ?? "Objekt konnte nicht registriert werden."}</small>}
    </div>
  );
}

function EngineeringChainStatusRows({
  part,
}: {
  part: { state: string; input?: unknown; output?: unknown; errorText?: string };
}) {
  const input = part.input && typeof part.input === "object" ? part.input as Record<string, unknown> : {};
  const pendingNames = [
    input.hardware_name,
    input.function_name,
    input.interface_name,
    input.message_name,
    input.signal_name,
  ].filter((name): name is string => typeof name === "string" && Boolean(name));
  const source = input.source && typeof input.source === "object" ? input.source as Record<string, unknown> : {};
  const destination = input.destination && typeof input.destination === "object"
    ? input.destination as Record<string, unknown>
    : {};
  const pairNames = [
    source.hardware_name,
    source.function_name,
    source.interface_name,
    source.message_name,
    source.signal_name,
    destination.hardware_name,
    destination.function_name,
    destination.interface_name,
  ].filter((name): name is string => typeof name === "string" && Boolean(name));
  const canonicalObjects = canonicalObjectsFromToolOutput(part.output);
  const items = canonicalObjects.length
    ? canonicalObjects.map((item) => ({ key: `${item.resource}:${item.id}`, name: item.name }))
    : (pendingNames.length ? pendingNames : pairNames).map((name, index) => ({ key: `${index}:${name}`, name }));

  return (
    <div className="eng-agent-chain-status" aria-live="polite">
      {items.map((item) => (
        <div className={`eng-agent-object-status ${part.state === "output-error" ? "error" : ""}`} key={item.key}>
          <strong>{item.name}</strong>
          <span>
            {part.state === "output-error"
              ? "Fehler"
              : part.state === "output-available"
                ? "gefunden · modelliert · registriert"
                : "gefunden · wird modelliert"}
          </span>
        </div>
      ))}
      {part.state === "output-error" && <small className="notice error">{part.errorText ?? "Engineering-Kette konnte nicht registriert werden."}</small>}
    </div>
  );
}

function summarizeToolOutput(output: unknown): string {
  if (!output || typeof output !== "object") return "Analyse abgeschlossen.";
  const value = output as Record<string, unknown>;
  if (value.blocked === true) return String(value.reason ?? "Voraussetzungen fehlen; Schritt wurde nicht ausgeführt.");
  if (typeof value.count === "number") {
    return `${value.count} ${value.count === 1 ? "Eintrag" : "Einträge"} gefunden.`;
  }
  if (Array.isArray(value.items)) {
    return `${value.items.length} ${value.items.length === 1 ? "Eintrag" : "Einträge"} gefunden.`;
  }
  if (typeof value.status === "string") return `Status: ${value.status}.`;
  if (typeof value.valid === "boolean") return value.valid ? "Technische Prüfung bestanden." : "Technische Prüfung mit Befunden abgeschlossen.";
  if (value.proposal || value.proposal_id) return "Ein prüfbarer Vorschlag wurde erstellt.";
  return "Analyse abgeschlossen. Details sind bei Bedarf einsehbar.";
}
