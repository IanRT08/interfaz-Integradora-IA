import { ViewTab } from "../types";

interface TopBarProps {
  activeView: ViewTab;
  onSelectView: (view: ViewTab) => void;
  scenarioName: string;
}

const TABS: Array<{ id: ViewTab; label: string }> = [
  { id: "simulador", label: "Simulador" },
  { id: "benchmarks", label: "Comparativa y Benchmarks" },
  { id: "metodologia", label: "Metodología y Pseudocódigo" },
];

export function TopBar({ activeView, onSelectView, scenarioName }: TopBarProps) {
  return (
    <header className="h-[44px] min-h-[44px] max-h-[44px] w-full bg-[#3B443C] text-[#E8E8E3] border-b border-[#C7AD8D] px-3 flex items-center justify-between select-none">
      <div className="flex items-center gap-3 min-w-0">
        <div className="flex items-center gap-2">
          <span className="inline-block w-2 h-2 bg-[#A4066A]" />
          <span className="font-tech-sans font-semibold text-[13px] tracking-wide text-[#E8E8E3] whitespace-nowrap">
            INEGI-ARPTP // Simulador de Búsqueda Heurística
          </span>
        </div>
        <span className="text-[#C7AD8D] text-xs hidden md:inline">|</span>
        <span className="font-tech-mono text-[11px] text-[#C7AD8D] truncate hidden md:inline">
          ACTIVO: {scenarioName}
        </span>
      </div>

      <nav className="flex items-center gap-1" aria-label="Selector de vista">
        {TABS.map((tab) => {
          const active = activeView === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectView(tab.id)}
              className={`px-2.5 py-1 text-[12px] font-medium rounded-[3px] border transition-colors cursor-pointer ${
                active
                  ? "bg-[#F4F4F0] text-[#3B443C] border-[#C7AD8D]"
                  : "bg-transparent text-[#E8E8E3] border-transparent hover:border-[#6F785B]"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
}
