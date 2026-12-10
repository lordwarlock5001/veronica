import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/auth/AuthLayout';
import FormField from '../components/auth/FormField';
import Button from '../components/common/Button';
import { useAuth } from '../context/AuthContext';
import { DEMO_ACCOUNT } from '../services/authService';

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: '', password: '' });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
    setFormError('');
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const next = {};
    if (!form.email.trim()) next.email = 'Enter your email.';
    if (!form.password) next.password = 'Enter your password.';
    setErrors(next);
    if (Object.keys(next).length) return;

    try {
      login(form.email, form.password);
      navigate(location.state?.from ?? '/', { replace: true });
    } catch (err) {
      setFormError(err.message);
    }
  };

  return (
    <AuthLayout
      title="Log in to Veronica"
      subtitle="Pick up your conversations where you left off."
      footer={
        <>
          New to Veronica? <Link to="/signup">Create an account</Link>
        </>
      }
    >
      <form className="auth__form" onSubmit={handleSubmit} noValidate>
        <FormField label="Email" type="email" autoComplete="email" value={form.email} onChange={update('email')} error={errors.email} autoFocus />
        <FormField label="Password" type="password" autoComplete="current-password" value={form.password} onChange={update('password')} error={errors.password} />
        {formError && (
          <p className="auth__alert" role="alert">
            {formError}
          </p>
        )}
        <Button type="submit" block size="lg">
          Log in
        </Button>
      </form>

      <div className="auth__demo">
        <p>
          Demo account: <code>{DEMO_ACCOUNT.email}</code> with password <code>{DEMO_ACCOUNT.password}</code>
        </p>
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            setForm({ email: DEMO_ACCOUNT.email, password: DEMO_ACCOUNT.password });
            setErrors({});
            setFormError('');
          }}
        >
          Fill in demo account
        </button>
      </div>
    </AuthLayout>
  );
}
