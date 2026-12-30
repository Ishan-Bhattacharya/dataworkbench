import type { ReactElement } from "react";

import type {
  Check,
  Finding,
  GroupPair,
  TestData,
  TestGroup,
  TestName,
} from "../engine/contracts";
import type { Noted } from "../engine/queries";
import { cellText, pValue, range, statistic } from "../format";
import { StatisticList } from "../inspector/StatisticList";
import { Notes } from "../Outcome";
import { useWorkspace } from "../workspace/store";
import { detailsOf } from "./details";
import { alternativeTo, TEST_NAMES } from "./questions";
import { sentenceOf } from "./sentence";

const CHECKS: Record<Check["kind"], string> = {
  shape: "Balanced values",
  spread: "Equal spread",
  expected_counts: "Enough rows per combination",
  independence: "Separate observations",
};

function verdict(passed: boolean | null): [string, string] {
  if (passed === null) {
    return ["Keep in mind", "text-muted"];
  }
  if (passed) {
    return ["Looks fine", "text-ink"];
  }
  return ["Take care", "text-warn"];
}

function Alternative({ test }: { test: TestName }): ReactElement {
  const { chooseTest } = useWorkspace();
  function use(): void {
    chooseTest({ test });
  }
  return (
    <button type="button" className="button mt-1" onClick={use}>
      Use {TEST_NAMES[test]}
    </button>
  );
}

function Checks({ finding, test }: { finding: Finding; test: TestName }): ReactElement {
  function toCheck(check: Check): ReactElement {
    const [word, style] = verdict(check.passed);
    const better = alternativeTo(test, check, finding.df);
    let button: ReactElement | null = null;
    if (better !== null) {
      button = <Alternative test={better} />;
    }
    return (
      <li key={check.kind}>
        <p>
          {CHECKS[check.kind]}: <span className={style}>{word}</span>
        </p>
        <p className="text-xs text-muted select-text">{check.detail}</p>
        {button}
      </li>
    );
  }
  return (
    <section aria-label="Assumptions" className="space-y-2">
      <h3 className="heading">Assumptions</h3>
      <ul className="space-y-2">{finding.checks.map(toCheck)}</ul>
    </section>
  );
}

function Table({
  label,
  headings,
  rows,
}: {
  label: string;
  headings: string[];
  rows: string[][];
}): ReactElement {
  function toHeading(text: string): ReactElement {
    return (
      <th key={text} scope="col" className="py-1 pr-4 text-left font-normal text-muted">
        {text}
      </th>
    );
  }
  function toCell(text: string, index: number): ReactElement {
    return (
      <td key={headings[index]} className="max-w-40 truncate py-1 pr-4" title={text}>
        {text}
      </td>
    );
  }
  function toRow(cells: string[], index: number): ReactElement {
    return (
      <tr key={index} className="border-t border-line">
        {cells.map(toCell)}
      </tr>
    );
  }
  return (
    <section className="space-y-1">
      <h3 className="heading">{label}</h3>
      <table aria-label={label} className="w-full tabular-nums select-text">
        <thead>
          <tr>{headings.map(toHeading)}</tr>
        </thead>
        <tbody>{rows.map(toRow)}</tbody>
      </table>
    </section>
  );
}

function Groups({ groups }: { groups: TestGroup[] }): ReactElement | null {
  if (groups.length === 0) {
    return null;
  }
  const counted = groups[0]?.mean === null;
  const headings = ["Group", "Rows", "Mean", "Median", "Std. dev."];
  let shown = headings.length;
  if (counted) {
    shown = 2;
  }
  function toRow({ name, rows, mean, median, std }: TestGroup): string[] {
    const numbers = [mean, median, std].map(statistic);
    return [cellText(name), rows.toLocaleString("en-US"), ...numbers].slice(0, shown);
  }
  return (
    <Table
      label="Groups"
      headings={headings.slice(0, shown)}
      rows={groups.map(toRow)}
    />
  );
}

function Pairs({ pairs }: { pairs: GroupPair[] }): ReactElement | null {
  if (pairs.length === 0) {
    return null;
  }
  const ranked = pairs[0]?.difference === null;
  let headings = ["First", "Second", "Difference", "95% interval", "p-value"];
  if (ranked) {
    headings = ["First", "Second", "p-value"];
  }
  function toRow(pair: GroupPair): string[] {
    const names = [cellText(pair.first), cellText(pair.second)];
    const chance = pValue(pair.p_value);
    if (ranked) {
      return [...names, chance];
    }
    return [...names, statistic(pair.difference), range(pair.low, pair.high), chance];
  }
  return (
    <div className="space-y-1">
      <Table label="Every two groups" headings={headings} rows={pairs.map(toRow)} />
      <p className="text-xs text-muted">
        Corrected for the number of comparisons (Bonferroni).
      </p>
    </div>
  );
}

export function TestResult({ found }: { found: Noted<TestData> }): ReactElement {
  const { data, notes } = found;
  const { finding, question } = data;
  return (
    <div className="h-full space-y-4 overflow-y-auto pr-2">
      <p className="text-base font-semibold select-text">{sentenceOf(data)}</p>
      <div className="grid gap-x-8 gap-y-4 lg:grid-cols-2">
        <div className="space-y-2">
          <StatisticList rows={detailsOf(data)} />
          <Notes notes={notes} />
        </div>
        <Checks finding={finding} test={question.test} />
      </div>
      <Groups groups={finding.groups} />
      <Pairs pairs={finding.pairs} />
    </div>
  );
}
