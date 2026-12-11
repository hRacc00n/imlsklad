import { useRef, useState } from 'react';
import {
  Bold,
  Italic,
  Strikethrough,
  Heading2,
  List,
  ListOrdered,
  Quote,
  Link2,
  Eye,
  Edit3,
  Check,
  X,
} from 'lucide-react';
import FormattedText from './FormattedText';
import './RichTextEditor.css';

function RichTextEditor({
  value = '',
  onChange,
  placeholder = 'Введите текст... Enter — перенос строки',
  rows = 5,
  disabled = false,
  compact = false,
  onSubmitShortcut = null,
  id,
}) {
  const textareaRef = useRef(null);
  const [mode, setMode] = useState('edit'); // 'edit' | 'preview'
  const [showLinkBox, setShowLinkBox] = useState(false);
  const [linkLabel, setLinkLabel] = useState('');
  const [linkUrl, setLinkUrl] = useState('');
  const [linkError, setLinkError] = useState('');

  const updateValueAndFocus = (nextText, selStart, selEnd) => {
    onChange(nextText);
    requestAnimationFrame(() => {
      const el = textareaRef.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(selStart, selEnd);
    });
  };

  const wrapSelection = (prefix, suffix, defaultPlaceholder) => {
    if (disabled) return;
    setMode('edit');
    const el = textareaRef.current;
    const text = value || '';
    if (!el) {
      onChange(`${text}${prefix}${defaultPlaceholder}${suffix}`);
      return;
    }

    const start = el.selectionStart;
    const end = el.selectionEnd;
    const selected = text.slice(start, end);

    // Если выделение уже обернуто — снимаем обертку
    const before = text.slice(Math.max(0, start - prefix.length), start);
    const after = text.slice(end, end + suffix.length);
    if (selected && before === prefix && after === suffix) {
      const next =
        text.slice(0, start - prefix.length) +
        selected +
        text.slice(end + suffix.length);
      updateValueAndFocus(next, start - prefix.length, end - prefix.length);
      return;
    }

    const inner = selected || defaultPlaceholder;
    const next = text.slice(0, start) + prefix + inner + suffix + text.slice(end);
    updateValueAndFocus(next, start + prefix.length, start + prefix.length + inner.length);
  };

  const toggleLinePrefix = (prefixType) => {
    if (disabled) return;
    setMode('edit');
    const el = textareaRef.current;
    const text = value || '';
    if (!el) return;

    const start = el.selectionStart;
    const end = el.selectionEnd;

    const lineStart = text.lastIndexOf('\n', start - 1) + 1;
    let lineEnd = text.indexOf('\n', end);
    if (lineEnd === -1) lineEnd = text.length;

    const block = text.slice(lineStart, lineEnd);
    const lines = block.split('\n');

    const transformed = lines.map((line, index) => {
      if (prefixType === 'heading') {
        if (/^##\s+/.test(line)) return line.replace(/^##\s+/, '');
        return `## ${line.replace(/^#{1,3}\s+/, '')}`;
      }
      if (prefixType === 'ul') {
        if (/^-\s+/.test(line)) return line.replace(/^-\s+/, '');
        return `- ${line}`;
      }
      if (prefixType === 'ol') {
        if (/^\d+\.\s+/.test(line)) return line.replace(/^\d+\.\s+/, '');
        return `${index + 1}. ${line}`;
      }
      if (prefixType === 'quote') {
        if (/^>\s?/.test(line)) return line.replace(/^>\s?/, '');
        return `> ${line}`;
      }
      return line;
    });

    const replacement = transformed.join('\n');
    const next = text.slice(0, lineStart) + replacement + text.slice(lineEnd);
    updateValueAndFocus(next, lineStart, lineStart + replacement.length);
  };

  const openLinkPopover = () => {
    if (disabled) return;
    setMode('edit');
    const el = textareaRef.current;
    const selected = el ? (value || '').slice(el.selectionStart, el.selectionEnd) : '';
    setLinkLabel(selected);
    setLinkUrl('https://');
    setLinkError('');
    setShowLinkBox(true);
  };

  const applyLink = () => {
    const trimmedUrl = linkUrl.trim();
    try {
      const parsed = new URL(trimmedUrl);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
        setLinkError('Укажите ссылку, начинающуюся с http:// или https://');
        return;
      }
    } catch {
      setLinkError('Некорректный адрес ссылки');
      return;
    }

    const label = linkLabel.trim() || trimmedUrl;
    const markdownLink = `[${label}](${trimmedUrl})`;
    const text = value || '';
    const el = textareaRef.current;
    const start = el ? el.selectionStart : text.length;
    const end = el ? el.selectionEnd : text.length;
    const next = text.slice(0, start) + markdownLink + text.slice(end);

    setShowLinkBox(false);
    setLinkError('');
    updateValueAndFocus(next, start + markdownLink.length, start + markdownLink.length);
  };

  const handleKeyDown = (e) => {
    // Ctrl/Cmd + Enter — отправка (если передан onSubmitShortcut)
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && onSubmitShortcut) {
      e.preventDefault();
      onSubmitShortcut();
      return;
    }

    // Ctrl/Cmd + B / I
    if ((e.ctrlKey || e.metaKey) && !e.altKey) {
      const key = e.key.toLowerCase();
      if (key === 'b') {
        e.preventDefault();
        wrapSelection('**', '**', 'жирный текст');
        return;
      }
      if (key === 'i') {
        e.preventDefault();
        wrapSelection('*', '*', 'курсив');
        return;
      }
    }

    // Автопродолжение списков по Enter
    if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
      const el = textareaRef.current;
      if (!el) return;
      const text = value || '';
      const pos = el.selectionStart;
      if (pos !== el.selectionEnd) return;

      const lineStart = text.lastIndexOf('\n', pos - 1) + 1;
      const currentLine = text.slice(lineStart, pos);

      const ulMatch = currentLine.match(/^(\s*)([-*•])\s(.*)$/);
      if (ulMatch) {
        e.preventDefault();
        if (!ulMatch[3].trim()) {
          // Пустой элемент списка — завершаем список
          const next = text.slice(0, lineStart) + text.slice(pos);
          updateValueAndFocus(next, lineStart, lineStart);
        } else {
          const insertion = `\n${ulMatch[1]}${ulMatch[2]} `;
          const next = text.slice(0, pos) + insertion + text.slice(pos);
          updateValueAndFocus(next, pos + insertion.length, pos + insertion.length);
        }
        return;
      }

      const olMatch = currentLine.match(/^(\s*)(\d+)\.\s(.*)$/);
      if (olMatch) {
        e.preventDefault();
        if (!olMatch[3].trim()) {
          const next = text.slice(0, lineStart) + text.slice(pos);
          updateValueAndFocus(next, lineStart, lineStart);
        } else {
          const nextNum = parseInt(olMatch[2], 10) + 1;
          const insertion = `\n${olMatch[1]}${nextNum}. `;
          const next = text.slice(0, pos) + insertion + text.slice(pos);
          updateValueAndFocus(next, pos + insertion.length, pos + insertion.length);
        }
      }
    }
  };

  return (
    <div className={`rte-container ${compact ? 'rte-compact' : ''} ${disabled ? 'rte-disabled' : ''}`}>
      <div className="rte-toolbar">
        <div className="rte-toolbar-group">
          <button
            type="button"
            className="rte-btn"
            onClick={() => wrapSelection('**', '**', 'жирный текст')}
            title="Жирный (Ctrl+B)"
            disabled={disabled}
          >
            <Bold size={15} />
          </button>
          <button
            type="button"
            className="rte-btn"
            onClick={() => wrapSelection('*', '*', 'курсив')}
            title="Курсив (Ctrl+I)"
            disabled={disabled}
          >
            <Italic size={15} />
          </button>
          <button
            type="button"
            className="rte-btn"
            onClick={() => wrapSelection('~~', '~~', 'текст')}
            title="Зачеркнутый"
            disabled={disabled}
          >
            <Strikethrough size={15} />
          </button>

          <span className="rte-divider" />

          <button
            type="button"
            className="rte-btn"
            onClick={() => toggleLinePrefix('heading')}
            title="Заголовок"
            disabled={disabled}
          >
            <Heading2 size={15} />
          </button>
          <button
            type="button"
            className="rte-btn"
            onClick={() => toggleLinePrefix('ul')}
            title="Маркированный список"
            disabled={disabled}
          >
            <List size={15} />
          </button>
          <button
            type="button"
            className="rte-btn"
            onClick={() => toggleLinePrefix('ol')}
            title="Нумерованный список"
            disabled={disabled}
          >
            <ListOrdered size={15} />
          </button>
          <button
            type="button"
            className="rte-btn"
            onClick={() => toggleLinePrefix('quote')}
            title="Цитата"
            disabled={disabled}
          >
            <Quote size={15} />
          </button>
          <button
            type="button"
            className={`rte-btn ${showLinkBox ? 'active' : ''}`}
            onClick={openLinkPopover}
            title="Вставить ссылку"
            disabled={disabled}
          >
            <Link2 size={15} />
          </button>
        </div>

        <button
          type="button"
          className={`rte-preview-toggle ${mode === 'preview' ? 'active' : ''}`}
          onClick={() => setMode((m) => (m === 'edit' ? 'preview' : 'edit'))}
          title={mode === 'preview' ? 'Вернуться к редактированию' : 'Предпросмотр'}
          disabled={disabled}
        >
          {mode === 'preview' ? (
            <>
              <Edit3 size={14} />
              <span>Редактор</span>
            </>
          ) : (
            <>
              <Eye size={14} />
              <span>Просмотр</span>
            </>
          )}
        </button>
      </div>

      {showLinkBox && (
        <div className="rte-link-popover">
          <div className="rte-link-fields">
            <input
              type="text"
              value={linkLabel}
              onChange={(e) => setLinkLabel(e.target.value)}
              placeholder="Текст ссылки (необязательно)"
            />
            <input
              type="url"
              value={linkUrl}
              onChange={(e) => {
                setLinkUrl(e.target.value);
                setLinkError('');
              }}
              placeholder="https://example.com"
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  applyLink();
                }
              }}
            />
            <button type="button" className="rte-link-apply" onClick={applyLink} title="Вставить">
              <Check size={15} />
            </button>
            <button
              type="button"
              className="rte-link-cancel"
              onClick={() => setShowLinkBox(false)}
              title="Отмена"
            >
              <X size={15} />
            </button>
          </div>
          {linkError && <div className="rte-link-error">{linkError}</div>}
        </div>
      )}

      {mode === 'edit' ? (
        <textarea
          id={id}
          ref={textareaRef}
          className="rte-textarea"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={rows}
          disabled={disabled}
        />
      ) : (
        <div className="rte-preview-pane">
          {value && value.trim() ? (
            <FormattedText text={value} />
          ) : (
            <span className="rte-preview-empty">Нет текста для предпросмотра</span>
          )}
        </div>
      )}
    </div>
  );
}

export default RichTextEditor;
