import React from 'react';
import './FormattedText.css';

function isSafeHttpUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return false;
  try {
    const parsed = new URL(rawUrl.trim());
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

function renderInline(line, keyPrefix) {
  if (!line) return null;

  // Токенизатор для inline-форматирования:
  // `code`, [label](url), **bold**, ~~strike~~, *italic*, https://url
  const tokenRegex =
    /(`[^`\n]+`)|(\[([^\]\n]+)\]\(([^)\s]+)\))|(\*\*([^*\n]+)\*\*)|(~~([^~\n]+)~~)|(\*([^*\n]+)\*)|(https?:\/\/[^\s<>()]+[^\s<>().,!?;:])/g;

  const nodes = [];
  let lastIndex = 0;
  let match;
  let partIdx = 0;

  while ((match = tokenRegex.exec(line)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(line.slice(lastIndex, match.index));
    }

    const key = `${keyPrefix}-i-${partIdx++}`;

    if (match[1]) {
      // `code`
      nodes.push(
        <code key={key} className="ft-inline-code">
          {match[1].slice(1, -1)}
        </code>
      );
    } else if (match[2]) {
      // [label](url)
      const label = match[3];
      const href = match[4];
      if (isSafeHttpUrl(href)) {
        nodes.push(
          <a
            key={key}
            href={href.trim()}
            target="_blank"
            rel="noopener noreferrer"
            className="ft-link"
            onClick={(e) => e.stopPropagation()}
          >
            {label}
          </a>
        );
      } else {
        nodes.push(label);
      }
    } else if (match[5]) {
      // **bold**
      nodes.push(<strong key={key}>{renderInline(match[6], key)}</strong>);
    } else if (match[7]) {
      // ~~strike~~
      nodes.push(<s key={key}>{renderInline(match[8], key)}</s>);
    } else if (match[9]) {
      // *italic*
      nodes.push(<em key={key}>{renderInline(match[10], key)}</em>);
    } else if (match[11]) {
      // Авто-ссылка http(s)://
      const href = match[11];
      if (isSafeHttpUrl(href)) {
        nodes.push(
          <a
            key={key}
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="ft-link"
            onClick={(e) => e.stopPropagation()}
          >
            {href}
          </a>
        );
      } else {
        nodes.push(href);
      }
    }

    lastIndex = tokenRegex.lastIndex;
  }

  if (lastIndex < line.length) {
    nodes.push(line.slice(lastIndex));
  }

  return nodes.length > 0 ? nodes : line;
}

function FormattedText({ text, className = '', compact = false, maxLength = null }) {
  if (!text) return null;

  let normalized = String(text).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  if (maxLength && normalized.length > maxLength) {
    normalized = normalized.slice(0, maxLength).trimEnd() + '…';
  }

  const lines = normalized.split('\n');
  const blocks = [];
  let idx = 0;
  let blockKey = 0;

  while (idx < lines.length) {
    const line = lines[idx];
    const trimmed = line.trim();

    // Пустые строки — разделители абзацев; если их больше одной, сохраняем доп. пустые строки
    if (!trimmed) {
      let emptyCount = 0;
      while (idx < lines.length && !lines[idx].trim()) {
        emptyCount += 1;
        idx += 1;
      }
      if (blocks.length > 0 && idx < lines.length && emptyCount > 1) {
        for (let e = 0; e < emptyCount - 1; e += 1) {
          blocks.push(<div key={`b-${blockKey++}`} className="ft-empty-line" aria-hidden="true" />);
        }
      }
      continue;
    }

    // Заголовки: # / ## / ###
    const headingMatch = line.match(/^\s*(#{1,3})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const content = headingMatch[2];
      const key = `b-${blockKey++}`;
      if (level === 1) {
        blocks.push(<h3 key={key} className="ft-h1">{renderInline(content, key)}</h3>);
      } else if (level === 2) {
        blocks.push(<h4 key={key} className="ft-h2">{renderInline(content, key)}</h4>);
      } else {
        blocks.push(<h5 key={key} className="ft-h3">{renderInline(content, key)}</h5>);
      }
      idx += 1;
      continue;
    }

    // Маркированный список: - / * / •
    if (/^\s*[-*•]\s+/.test(line)) {
      const items = [];
      const listKey = `b-${blockKey++}`;
      while (idx < lines.length && /^\s*[-*•]\s+/.test(lines[idx])) {
        const itemText = lines[idx].replace(/^\s*[-*•]\s+/, '');
        const itemKey = `${listKey}-li-${items.length}`;
        items.push(<li key={itemKey}>{renderInline(itemText, itemKey)}</li>);
        idx += 1;
      }
      blocks.push(<ul key={listKey} className="ft-list ft-ul">{items}</ul>);
      continue;
    }

    // Нумерованный список: 1. или 1)
    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items = [];
      const listKey = `b-${blockKey++}`;
      while (idx < lines.length && /^\s*\d+[.)]\s+/.test(lines[idx])) {
        const itemText = lines[idx].replace(/^\s*\d+[.)]\s+/, '');
        const itemKey = `${listKey}-li-${items.length}`;
        items.push(<li key={itemKey}>{renderInline(itemText, itemKey)}</li>);
        idx += 1;
      }
      blocks.push(<ol key={listKey} className="ft-list ft-ol">{items}</ol>);
      continue;
    }

    // Цитата: > text
    if (/^\s*>\s?/.test(line)) {
      const quoteLines = [];
      const quoteKey = `b-${blockKey++}`;
      while (idx < lines.length && /^\s*>\s?/.test(lines[idx])) {
        quoteLines.push(lines[idx].replace(/^\s*>\s?/, ''));
        idx += 1;
      }
      blocks.push(
        <blockquote key={quoteKey} className="ft-quote">
          {quoteLines.map((qLine, qIdx) => (
            <React.Fragment key={`${quoteKey}-q-${qIdx}`}>
              {qIdx > 0 && <br />}
              {renderInline(qLine, `${quoteKey}-q-${qIdx}`)}
            </React.Fragment>
          ))}
        </blockquote>
      );
      continue;
    }

    // Обычный абзац: собираем строки до пустой строки или нового блока,
    // сохраняя КАЖДЫЙ одинарный перенос строки через <br />
    const paraLines = [];
    const paraKey = `b-${blockKey++}`;
    while (
      idx < lines.length &&
      lines[idx].trim() !== '' &&
      !/^\s*(#{1,3})\s+/.test(lines[idx]) &&
      !/^\s*[-*•]\s+/.test(lines[idx]) &&
      !/^\s*\d+[.)]\s+/.test(lines[idx]) &&
      !/^\s*>\s?/.test(lines[idx])
    ) {
      paraLines.push(lines[idx]);
      idx += 1;
    }

    blocks.push(
      <p key={paraKey} className="ft-p">
        {paraLines.map((pLine, pIdx) => (
          <React.Fragment key={`${paraKey}-l-${pIdx}`}>
            {pIdx > 0 && <br />}
            {renderInline(pLine, `${paraKey}-l-${pIdx}`)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return (
    <div className={`formatted-text ${compact ? 'formatted-text-compact' : ''} ${className}`.trim()}>
      {blocks}
    </div>
  );
}

export default FormattedText;
