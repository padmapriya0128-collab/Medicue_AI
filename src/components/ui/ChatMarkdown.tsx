"use client";

import React from "react";

/**
 * Unescapes escaped Markdown punctuation (e.g. \*\*Screenings\*\* -> **Screenings**)
 * and normalizes inline numbered sections / bullet runs into clean vertical blocks
 * without altering the underlying medical wording.
 */
export function normalizeChatMarkdown(raw: string): string {
  if (!raw) return "";

  let text = raw.replace(/\r\n?/g, "\n");

  // Unescape common escaped Markdown characters emitted by LLMs
  text = text.replace(/\\([*_`#\-])/g, "$1");

  // Break inline numbered bold sections like "... 2. **Vaccinations**" onto new lines
  text = text.replace(
    /([^\n])\s+(\d+\.\s+\*\*[^*]+\*\*)/g,
    "$1\n\n$2",
  );

  // Break inline bullets after a heading or sentence when multiple " - " items appear on one line
  const lines = text.split("\n");
  const normalizedLines: string[] = [];

  for (const line of lines) {
    const trimmed = line.trim();
    // Match heading followed by inline bullet items: "1. **Screenings** - Q1? - Q2?"
    const inlineSectionMatch = trimmed.match(
      /^((\d+\.\s+)?\*\*[^*]+\*\*|#{1,6}\s+.+?)(?:\s*:\s*|\s+)-\s+(.*)$/,
    );
    if (inlineSectionMatch) {
      const heading = inlineSectionMatch[1].trim();
      const rest = inlineSectionMatch[3];
      normalizedLines.push(heading);
      normalizedLines.push("");
      const parts = rest.split(/\s+-\s+(?=[A-Z0-9*"'`])/);
      for (const part of parts) {
        if (part.trim()) {
          normalizedLines.push(`- ${part.trim()}`);
        }
      }
      continue;
    }

    // Match lines with multiple inline " - " bullet items (at least 2)
    if (
      !/^[-*•]\s+/.test(trimmed) &&
      (trimmed.match(/\s+-\s+[A-Z0-9*"'`]/g) ?? []).length >= 2
    ) {
      const firstIdx = trimmed.search(/\s+-\s+[A-Z0-9*"'`]/);
      const lead = trimmed.slice(0, firstIdx).trim();
      const tail = trimmed.slice(firstIdx).replace(/^\s+-\s+/, "");
      if (lead) {
        normalizedLines.push(lead);
        normalizedLines.push("");
      }
      for (const part of tail.split(/\s+-\s+(?=[A-Z0-9*"'`])/)) {
        if (part.trim()) {
          normalizedLines.push(`- ${part.trim()}`);
        }
      }
      continue;
    }

    normalizedLines.push(line);
  }

  return normalizedLines.join("\n");
}

/**
 * Renders inline Markdown tokens (**bold**, *italic*, `code`) safely as React nodes.
 * Zero dangerouslySetInnerHTML usage.
 */
function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern =
    /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\n]+\*|(?<!\w)_[^_\n]+_(?!\w))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      nodes.push(
        <strong
          key={`${keyPrefix}-b-${idx++}`}
          className="font-semibold text-charcoal"
        >
          {token.slice(2, -2)}
        </strong>,
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={`${keyPrefix}-c-${idx++}`}
          className="rounded bg-clinical-white/80 border border-navy-grey px-1 py-0.5 font-medical text-xs text-medical-blue break-words"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else {
      nodes.push(
        <em key={`${keyPrefix}-i-${idx++}`} className="italic">
          {token.slice(1, -1)}
        </em>,
      );
    }
    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

interface ListEntry {
  indent: number;
  ordered: boolean;
  text: string;
  children: ListEntry[];
}

function parseListLine(
  line: string,
): { indent: number; ordered: boolean; text: string } | null {
  const ulMatch = line.match(/^(\s*)[-*•]\s+(.*)$/);
  if (ulMatch) {
    return {
      indent: ulMatch[1].replace(/\t/g, "  ").length,
      ordered: false,
      text: ulMatch[2].trim(),
    };
  }
  const olMatch = line.match(/^(\s*)\d+\.\s+(.*)$/);
  if (olMatch) {
    return {
      indent: olMatch[1].replace(/\t/g, "  ").length,
      ordered: true,
      text: olMatch[2].trim(),
    };
  }
  return null;
}

function buildListTree(items: { indent: number; ordered: boolean; text: string }[]): ListEntry[] {
  const root: ListEntry[] = [];
  const stack: ListEntry[] = [];

  for (const item of items) {
    const entry: ListEntry = { ...item, children: [] };
    while (stack.length > 0 && stack[stack.length - 1].indent >= item.indent) {
      stack.pop();
    }
    if (stack.length === 0) {
      root.push(entry);
    } else {
      stack[stack.length - 1].children.push(entry);
    }
    stack.push(entry);
  }

  return root;
}

function renderListTree(
  entries: ListEntry[],
  keyPrefix: string,
  depth = 0,
): React.ReactNode {
  if (entries.length === 0) return null;
  const ordered = entries[0].ordered;
  const ListTag = ordered ? "ol" : "ul";
  const listClass = ordered
    ? "list-decimal pl-5 space-y-1.5"
    : depth === 0
      ? "list-disc pl-5 space-y-1.5"
      : "list-[circle] pl-5 mt-1.5 space-y-1";

  return (
    <ListTag key={keyPrefix} className={listClass}>
      {entries.map((entry, idx) => (
        <li
          key={`${keyPrefix}-li-${idx}`}
          className="text-sm font-sans leading-relaxed text-charcoal break-words"
        >
          <span>{renderInline(entry.text, `${keyPrefix}-li-${idx}`)}</span>
          {entry.children.length > 0 &&
            renderListTree(entry.children, `${keyPrefix}-sub-${idx}`, depth + 1)}
        </li>
      ))}
    </ListTag>
  );
}

interface ChatMarkdownProps {
  content: string;
}

/**
 * Safe, structured Markdown renderer for MediCue AI Health Chat responses.
 * Formats headings, bold/italic text, ordered/unordered/nested lists,
 * paragraphs, and escaped Markdown artifacts into clean vertical sections.
 */
export function ChatMarkdown({ content }: ChatMarkdownProps) {
  const normalized = normalizeChatMarkdown(content);
  const lines = normalized.split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockIdx = 0;

  while (i < lines.length) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Markdown headings (# ... ######)
    const headingMatch = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = headingMatch[2].trim();
      const HeadingTag = level <= 2 ? "h3" : "h4";
      blocks.push(
        <HeadingTag
          key={`h-${blockIdx++}`}
          className="font-heading text-sm font-semibold text-medical-blue pt-2 first:pt-0 leading-snug"
        >
          {renderInline(headingText, `h-${blockIdx}`)}
        </HeadingTag>,
      );
      i++;
      continue;
    }

    // Standalone bold section heading: "**Screenings**" or "1. **Screenings**"
    const boldHeadingMatch = trimmed.match(/^(?:\d+\.\s+)?\*\*([^*]+)\*\*:?\s*$/);
    if (boldHeadingMatch) {
      blocks.push(
        <h4
          key={`bh-${blockIdx++}`}
          className="font-heading text-sm font-semibold text-medical-blue pt-2 first:pt-0 leading-snug"
        >
          {boldHeadingMatch[1].trim()}
        </h4>,
      );
      i++;
      continue;
    }

    // Consecutive list items (supporting nesting and mixed ordered/unordered)
    if (parseListLine(rawLine)) {
      const listItems: { indent: number; ordered: boolean; text: string }[] = [];
      while (i < lines.length) {
        const parsed = parseListLine(lines[i]);
        if (!parsed) break;
        listItems.push(parsed);
        i++;
      }
      const tree = buildListTree(listItems);
      blocks.push(
        <div key={`list-${blockIdx++}`}>
          {renderListTree(tree, `list-${blockIdx}`)}
        </div>,
      );
      continue;
    }

    // Paragraph lines (preserve single line breaks inside paragraphs)
    const paraLines: string[] = [];
    while (i < lines.length) {
      const current = lines[i];
      const currentTrimmed = current.trim();
      if (
        !currentTrimmed ||
        /^#{1,6}\s+/.test(currentTrimmed) ||
        /^(?:\d+\.\s+)?\*\*([^*]+)\*\*:?\s*$/.test(currentTrimmed) ||
        parseListLine(current)
      ) {
        break;
      }
      paraLines.push(currentTrimmed);
      i++;
    }

    if (paraLines.length > 0) {
      const key = `p-${blockIdx++}`;
      blocks.push(
        <p
          key={key}
          className="text-sm font-sans leading-relaxed text-charcoal break-words"
        >
          {paraLines.map((pl, plIdx) => (
            <React.Fragment key={`${key}-ln-${plIdx}`}>
              {plIdx > 0 && <br />}
              {renderInline(pl, `${key}-ln-${plIdx}`)}
            </React.Fragment>
          ))}
        </p>,
      );
    }
  }

  return <div className="space-y-2.5 break-words">{blocks}</div>;
}
