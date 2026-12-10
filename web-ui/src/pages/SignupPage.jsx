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

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
    setFormError('');
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const next = validate(form);
    setErrors(next);
    if (Object.keys(next).length) return;

    try {
      signup({ name: form.name, email: form.email, password: form.password });
      navigate('/', { replace: true });
    } catch (err) {
      setFormError(err.message);
    }
  };

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Your chats and settings are saved in this browser."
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
        <Button type="submit" block size="lg">
          Create account
        </Button>
      </form>
    </AuthLayout>
  );
}
