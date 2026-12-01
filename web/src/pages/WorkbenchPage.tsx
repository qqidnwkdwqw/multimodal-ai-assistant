import { useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";

import type { DocumentSummary } from "@/api/types";
import { DocumentBrowser } from "@/features/documents/DocumentBrowser";
import { DocumentDetailDrawer } from "@/features/documents/DocumentDetailDrawer";
import { UploadPanel } from "@/features/documents/UploadPanel";
import { QueryChatPanel } from "@/features/chat/QueryChatPanel";
import { EvaluationSetManager } from "@/features/evaluations/EvaluationSetManager";
import { ExperimentRunnerForm } from "@/features/evaluations/ExperimentRunnerForm";
import { ReportViewer } from "@/features/evaluations/ReportViewer";
import { ResultsCenterBoard } from "@/features/results/ResultsCenterBoard";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

/** AI 工作台：文档与知识库 / 检索与问答 / 实验与评估 / 结果中心。 */
export function WorkbenchPage() {
  const { section = "documents" } = useParams();
  const navigate = useNavigate();

  const [detailDocument, setDetailDocument] = useState<DocumentSummary | null>(
    null,
  );

  const validSections = ["documents", "chat", "evaluations", "results"];

  if (!validSections.includes(section)) {
    return <Navigate to="/workbench/documents" replace />;
  }

  return (
    <div className="flex h-full flex-col">
      <div className="border-b border-neutral-200 bg-white px-6 pt-4">
        <h1 className="mb-3 text-lg font-semibold">AI 工作台</h1>
        <Tabs
          value={section}
          onValueChange={(value) => navigate(`/workbench/${value}`)}
        >
          <TabsList className="mb-0 rounded-b-none">
            <TabsTrigger value="documents">文档与知识库</TabsTrigger>
            <TabsTrigger value="chat">检索与问答</TabsTrigger>
            <TabsTrigger value="evaluations">实验与评估</TabsTrigger>
            <TabsTrigger value="results">结果中心</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      <div className="min-h-0 flex-1 overflow-auto p-4">
        {section === "documents" && (
          <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="h-full lg:col-span-1">
              <UploadPanel />
            </div>
            <div className="h-full lg:col-span-2">
              <DocumentBrowser
                onOpenDetail={(document) => setDetailDocument(document)}
              />
            </div>
          </div>
        )}

        {section === "chat" && (
          <div className="h-full">
            <QueryChatPanel />
          </div>
        )}

        {section === "evaluations" && (
          <div className="space-y-4">
            <ExperimentRunnerForm />
            <EvaluationSetManager />
            <div className="h-[480px]">
              <ReportViewer />
            </div>
          </div>
        )}

        {section === "results" && (
          <div className="h-full">
            <ResultsCenterBoard />
          </div>
        )}
      </div>

      <DocumentDetailDrawer
        document={detailDocument}
        open={detailDocument !== null}
        onOpenChange={(open) => !open && setDetailDocument(null)}
      />
    </div>
  );
}
