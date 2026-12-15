import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/auth/AuthLayout';
import FormField from '../components/auth/FormField';
import Button from '../components/common/Button';
import { useAuth } from '../context/AuthContext';

const EMPTY = { name: '', email: '', password: '', confirm: '' };

function validate(form) {
  const errors = {};
  if (!form.name.trim()) errors.name = 'Enter your full name.';
  if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) errors.email = 'Enter a valid email address.';
  if (form.password.length < 8) errors.password = 'Use at least 8 characters.';
  if (form.confirm !== form.password) errors.confirm = 'Passwords don’t match.';
  return errors;
}

export default function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
    setFormError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const next = validate(form);
    setErrors(next);
    if (Object.keys(next).length) return;

    setSubmitting(true);
    try {
      await signup({ name: form.name, email: form.email, password: form.password });
      navigate('/', { replace: true });
    } catch (err) {
      setFormError(err.message);
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Your account and chats are saved on the Veronica server."
      footer={
        <>
          Already have an account? <Link to="/login">Log in</Link>
        </>
      }
    >
      <form className="auth__form" onSubmit={handleSubmit} noValidate>
        <FormField label="Full name" autoComplete="name" value={form.name} onChange={update('name')} error={errors.name} autoFocus />
        <FormField label="Email" type="email" autoComplete="email" value={form.email} onChange={update('email')} error={errors.email} />
        <FormField label="Password" type="password" autoComplete="new-password" value={form.password} onChange={update('password')} error={errors.password} />
        <FormField label="Confirm password" type="password" autoComplete="new-password" value={form.confirm} onChange={update('confirm')} error={errors.confirm} />
        {formError && (
          <p className="auth__alert" role="alert">
            {formError}
          </p>
        )}
        <Button type="submit" block size="lg" disabled={submitting}>
          {submitting ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
    </AuthLayout>
  );
}
