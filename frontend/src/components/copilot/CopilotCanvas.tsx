"use client";

import React from "react";
import {
  BarChart2,
  Database,
  Factory,
  FileText,
  Sparkles,
} from "lucide-react";
import { DynamicChart } from "@/components/charts/DynamicChart";
import { CopilotMetadata } from "@/lib/api";

interface CopilotCanvasProps {
  metadata: CopilotMetadata | null;
}

export function CopilotCanvas({ metadata }: CopilotCanvasProps) {
  if (!metadata) {
    return (
      <div className="flex h-full flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#0d1322]/60 p-8 text-center">
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-400">
          <Sparkles className="h-6 w-6" />
        </div>
        <h3 className="text-base font-semibold text-white">
          Generative BI Canvas
        </h3>
        <p className="mt-2 max-w-sm text-xs leading-relaxed text-slate-400">
          Ask the Copilot a question on the left. Live SQL charts, brand
          document citations, and industrial plant telemetry will appear here
          automatically.
        </p>
      </div>
    );
  }

  const { intent, sql_payload, rag_citations, plant_status } = metadata;

  return (
    <div className="space-y-5 overflow-y-auto pr-1">
      {/* Active Agent Route Badge */}
      <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#0d1322] px-4 py-3">
        <span className="text-xs font-medium text-slate-400">
          LangGraph Execution Route
        </span>
        <span className="rounded-full bg-indigo-500/15 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-indigo-400">
          {intent.replace(/_/g, " ")}
        </span>
      </div>

      {/* Dynamic SQL Visualization Card */}
      {sql_payload && (
        <div className="rounded-2xl border border-slate-800 bg-[#0d1322] p-5">
          <div className="mb-3 flex items-center gap-2">
            <BarChart2 className="h-4 w-4 text-indigo-400" />
            <h3 className="text-sm font-semibold text-white">
              Live SQL Analytics Output
            </h3>
          </div>
          <p className="mb-4 text-xs text-slate-300">
            {sql_payload.executive_summary}
          </p>

          <DynamicChart
            chartType={sql_payload.chart_type}
            data={sql_payload.rows}
            xAxis={sql_payload.x_axis}
            yAxis={sql_payload.y_axis}
            height={260}
          />

          <details className="mt-4 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
            <summary className="flex cursor-pointer items-center gap-1.5 font-medium text-indigo-400">
              <Database className="h-3.5 w-3.5" />
              Inspect Read-Only PostgreSQL Query
            </summary>
            <pre className="mt-2 overflow-x-auto text-[11px] text-slate-300">
              {sql_payload.sql_query}
            </pre>
          </details>
        </div>
      )}

      {/* Industrial Plant Capacity Telemetry (MQTT / OPC UA) */}
      {plant_status && plant_status.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-[#0d1322] p-5">
          <div className="mb-3 flex items-center gap-2">
            <Factory className="h-4 w-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-white">
              Real-Time Plant Capacity (MQTT Bridge)
            </h3>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {plant_status.map((line) => {
              const isLow = line.available_capacity_pct < 25;
              return (
                <div
                  key={line.line_id}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-white">
                      {line.line_id}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        isLow
                          ? "bg-red-500/15 text-red-400"
                          : "bg-emerald-500/15 text-emerald-400"
                      }`}
                    >
                      {line.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    SKU: <span className="text-slate-200">{line.product_sku}</span>
                  </p>
                  <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full ${
                        isLow ? "bg-red-500" : "bg-cyan-400"
                      }`}
                      style={{ width: `${line.available_capacity_pct}%` }}
                    />
                  </div>
                  <p className="mt-1 text-right text-[11px] font-medium text-slate-300">
                    {line.available_capacity_pct}% Available
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Hybrid RAG Document Citations */}
      {rag_citations && rag_citations.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-[#0d1322] p-5">
          <div className="mb-3 flex items-center gap-2">
            <FileText className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">
              Grounded Knowledge Sources
            </h3>
          </div>
          <div className="flex flex-wrap gap-2">
            {rag_citations.map((filename, idx) => (
              <span
                key={`${filename}-${idx}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300"
              >
                <FileText className="h-3.5 w-3.5" />
                {filename}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
