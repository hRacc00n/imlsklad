import { useState } from 'react';
import ActionButton from '../common/ActionButton';
import RichTextEditor from '../common/RichTextEditor';
import './CommentInput.css';

function CommentInput({ onSend, disabled }) {
  const [text, setText] = useState('');

  const handleSubmit = () => {
    if (text.trim() && !disabled) {
      onSend(text.trim());
      setText('');
    }
  };

  return (
    <div className="comment-input-wrap">
      <RichTextEditor
        value={text}
        onChange={setText}
        placeholder="Написать комментарий... Enter — перенос строки, Ctrl+Enter — отправить"
        rows={3}
        compact
        disabled={disabled}
        onSubmitShortcut={handleSubmit}
      />
      <div className="comment-input-actions">
        <ActionButton
          variant="primary"
          size="medium"
          onClick={handleSubmit}
          disabled={disabled || !text.trim()}
        >
          Отправить
        </ActionButton>
      </div>
    </div>
  );
}

export default CommentInput;
