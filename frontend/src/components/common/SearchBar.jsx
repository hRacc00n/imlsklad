import { useState, useEffect, useRef } from 'react';
import { Search, X } from 'lucide-react';
import './SearchBar.css';

function SearchBar({ onSearch, placeholder = 'Поиск...', debounceMs = 300 }) {
  const [query, setQuery] = useState('');
  const [isFocused, setIsFocused] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      onSearch(query);
    }, debounceMs);

    return () => clearTimeout(timer);
  }, [query, debounceMs, onSearch]);

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      onSearch(query);
    }
    if (e.key === 'Escape') {
      setQuery('');
      onSearch('');
    }
  };

  const handleClear = () => {
    setQuery('');
    onSearch('');
    inputRef.current?.focus();
  };

  return (
    <div className={`search-bar ${isFocused ? 'search-bar-focused' : ''}`}>
      <Search size={15} className="search-icon" aria-hidden="true" />
      <input
        ref={inputRef}
        type="text"
        className="search-input"
        placeholder={placeholder}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => setIsFocused(true)}
        onBlur={() => setIsFocused(false)}
        onKeyDown={handleKeyDown}
      />
      {query.length > 0 && (
        <button
          type="button"
          className="search-clear-btn"
          onClick={handleClear}
          title="Очистить"
          aria-label="Очистить поиск"
        >
          <X size={13} />
        </button>
      )}
    </div>
  );
}

export default SearchBar;
