import type { ComponentProps } from 'react'

const variants = {
  primary: 'bg-brand text-white not-aria-disabled:hover:bg-brand/90',
  secondary: 'border border-brand bg-white text-brand not-aria-disabled:hover:bg-brand-soft',
}

interface ButtonProps extends ComponentProps<'button'> {
  variant?: keyof typeof variants
}

export function Button({ variant = 'primary', className = '', ...props }: ButtonProps) {
  return (
    <button
      type="button"
      className={`flex h-12 items-center justify-center gap-2 rounded-lg px-4 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand aria-disabled:cursor-not-allowed ${variants[variant]} ${className}`}
      {...props}
    />
  )
}
