import { useState } from 'react';
import axios from 'axios';
import { Package, ArrowRight } from 'lucide-react';
import './Login.css';

function Login({ onLogin }) {
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const response = await axios.post('/api/login', { login, password });

      if (response.data.success) {
        onLogin(response.data.user);
      } else {
        setError(response.data.message || 'Неверный логин или пароль');
      }
    } catch (err) {
      const serverMsg = err?.response?.data?.message || err?.response?.data?.error;
      if (err?.response?.status === 401) {
        setError(serverMsg || 'Неверный логин или пароль');
      } else if (err?.response?.status === 429) {
        setError(serverMsg || 'Слишком много попыток входа. Попробуйте позже');
      } else {
        setError(serverMsg || 'Ошибка соединения с сервером');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-container">
      <div className="login-box">
        <div className="login-brand">
          <div className="login-brand-mark">
            <Package size={24} strokeWidth={2.2} />
          </div>
          <h1 className="logo-title">IMLSKLAD</h1>
          <p className="logo-subtitle">Корпоративный логистический центр</p>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          <div className="form-group">
            <label htmlFor="login-input">Логин</label>
            <input
              id="login-input"
              type="text"
              value={login}
              onChange={(e) => setLogin(e.target.value)}
              required
              autoComplete="username"
              placeholder="Введите логин"
            />
          </div>

          <div className="form-group">
            <label htmlFor="password-input">Пароль</label>
            <input
              id="password-input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              placeholder="Введите пароль"
            />
          </div>

          {error && <div className="error-message">{error}</div>}

          <button type="submit" className="login-btn" disabled={loading}>
            <span>{loading ? 'Выполняется вход...' : 'Войти в систему'}</span>
            {!loading && <ArrowRight size={17} />}
          </button>
        </form>
      </div>
    </div>
  );
}

export default Login;
