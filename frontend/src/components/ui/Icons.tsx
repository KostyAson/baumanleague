import type { ReactNode, SVGProps } from 'react';

type IconProps = SVGProps<SVGSVGElement>;

function StrokeIcon({ children, ...props }: IconProps & { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={18}
      height={18}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {children}
    </svg>
  );
}

function FillIcon({ children, ...props }: IconProps & { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={18}
      height={18}
      fill="currentColor"
      aria-hidden="true"
      {...props}
    >
      {children}
    </svg>
  );
}

export function ArrowRightIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M4 12h15" />
      <path d="m13 6 6 6-6 6" />
    </StrokeIcon>
  );
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="m9 5 7 7-7 7" />
    </StrokeIcon>
  );
}

export function ChevronLeftIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="m15 5-7 7 7 7" />
    </StrokeIcon>
  );
}

export function ArrowUpIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M12 19V5" />
      <path d="m6 11 6-6 6 6" />
    </StrokeIcon>
  );
}

export function ArrowDownIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M12 5v14" />
      <path d="m6 13 6 6 6-6" />
    </StrokeIcon>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5" />
    </StrokeIcon>
  );
}

export function ChevronDownIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="m6 9 6 6 6-6" />
    </StrokeIcon>
  );
}

export function TrophyIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M8 4h8v5.5a4 4 0 0 1-8 0V4Z" />
      <path d="M8 6H5.4a2.4 2.4 0 0 0 2.4 3" />
      <path d="M16 6h2.6a2.4 2.4 0 0 1-2.4 3" />
      <path d="M12 13.5V17" />
      <path d="M9.5 20h5" />
      <path d="M10 17h4l.6 3H9.4l.6-3Z" />
    </StrokeIcon>
  );
}

export function StarIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="m12 3.6 2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.9 1-5.9-4.3-4.2 5.9-.8L12 3.6Z" />
    </StrokeIcon>
  );
}

export function HistoryIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.6" />
      <path d="M4 4.5v4.2h4.2" />
      <path d="M12 8v4.2l2.8 1.7" />
    </StrokeIcon>
  );
}

export function MenuIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M4 7h16M4 12h16M4 17h16" />
    </StrokeIcon>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="m6 6 12 12M18 6 6 18" />
    </StrokeIcon>
  );
}

export function CalendarIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <rect x="3.5" y="5" width="17" height="15.5" rx="2.5" />
      <path d="M8 3v4M16 3v4M3.5 10h17" />
    </StrokeIcon>
  );
}

export function MapPinIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M20 10.2c0 5.2-8 11.3-8 11.3S4 15.4 4 10.2a8 8 0 1 1 16 0Z" />
      <circle cx="12" cy="10" r="2.7" />
    </StrokeIcon>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <path d="M20 7v5h-5" />
      <path d="M4.8 16.2A8 8 0 0 1 18.8 7L20 12" />
      <path d="M4 17v-5h5" />
      <path d="M19.2 7.8A8 8 0 0 1 5.2 17L4 12" />
    </StrokeIcon>
  );
}

export function BallIcon(props: IconProps) {
  return (
    <StrokeIcon {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="m12 7.3 3.6 2.6-1.4 4.2H9.8L8.4 9.9 12 7.3Z" />
      <path d="M12 3.1v4.2M20.8 9.2l-4.2.7M16.6 20l-2.1-3.7M7.4 20l2.1-3.7M3.2 9.2l4.2.7" />
    </StrokeIcon>
  );
}

export function TelegramIcon(props: IconProps) {
  return (
    <FillIcon {...props}>
      <path d="M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z" />
    </FillIcon>
  );
}

export function VkIcon(props: IconProps) {
  return (
    <FillIcon {...props}>
      <path d="M15.07 2H8.93C3.33 2 2 3.33 2 8.93v6.14C2 20.67 3.33 22 8.93 22h6.14c5.6 0 6.93-1.33 6.93-6.93V8.93C22 3.33 20.67 2 15.07 2zm3.58 14.62h-1.66c-.62 0-.81-.5-1.93-1.64-.97-1.02-1.4-1.16-1.64-1.16-.34 0-.43.12-.43.72v1.45c0 .52-.17.84-1.6.84-2.35 0-4.95-1.42-6.34-4.06-2.1-3.72-2.7-6.5-2.7-7.06 0-.39.12-.75.78-.75h1.66c.58 0 .8.26.97.88.94 3.2 2.5 5.98 3.15 5.98.24 0 .35-.11.35-.72V9.48c-.08-1.5-.88-1.61-.88-2.15 0-.3.24-.58.63-.58h2.6c.49 0 .66.26.66.83v3.34c0 .5.22.67.36.67.24 0 .44-.17.88-.61 1.37-1.52 2.39-3.86 2.39-3.86.21-.44.46-.61.94-.61h1.66c.58 0 .7.3.58.83-.26 1.22-2.8 4.8-2.8 4.8-.23.38-.32.55 0 .95.22.3 1.08 1.05 1.63 1.7 1.02 1.2 1.8 2.2 2.01 2.9.2.7-.35.7-.8.7z" />
    </FillIcon>
  );
}
