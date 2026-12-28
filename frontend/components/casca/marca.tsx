import Link from "next/link";

import { cn } from "@/lib/utils";

type PropsMarca = {
  /** Com `href`, a marca vira link para o início; sem, é só texto. */
  href?: string;
  className?: string;
};

/** Marca Neuro**Thay**, com "Thay" no acento. */
export function Marca({ href, className }: PropsMarca) {
  const classes = cn(
    "block text-marca font-bold tracking-[-0.01em] text-texto no-underline",
    className,
  );
  const conteudo = (
    <>
      Neuro<span className="text-acento">Thay</span>
    </>
  );
  return href ? (
    <Link href={href} className={classes}>
      {conteudo}
    </Link>
  ) : (
    <p className={classes}>{conteudo}</p>
  );
}
