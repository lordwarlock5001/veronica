export default function Button({ variant = 'primary', size = 'md', block = false, className = '', type = 'button', children, ...props }) {
  const classes = ['btn', `btn--${variant}`, `btn--${size}`, block && 'btn--block', className].filter(Boolean).join(' ');
  return (
    <button type={type} className={classes} {...props}>
      {children}
    </button>
  );
}

export function IconButton({ label, className = '', type = 'button', children, ...props }) {
  return (
    <button type={type} className={`icon-btn ${className}`} aria-label={label} title={label} {...props}>
      {children}
    </button>
  );
}
