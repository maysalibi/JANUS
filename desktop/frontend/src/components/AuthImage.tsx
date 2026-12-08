import React, { useEffect, useState } from "react";
import { getAuthToken } from "../services/api";

const API_BASE = "http://127.0.0.1:8742/api/v1";

interface AuthImageProps {
  apiPath: string;
  alt: string;
  className?: string;
}

export function AuthImage({ apiPath, alt, className = "" }: AuthImageProps) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    const token = getAuthToken();

    fetch(`${API_BASE}${apiPath}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => {
        if (!res.ok) throw new Error("Failed");
        return res.blob();
      })
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setSrc(objectUrl);
        setFailed(false);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [apiPath]);

  if (failed || !src) {
    return (
      <div
        className={`bg-[#0D1219] border border-[#273442] flex items-center justify-center text-[10px] font-mono text-[#94A2B2] ${className}`}
      >
        {failed ? "NO IMAGE" : "..."}
      </div>
    );
  }

  return <img src={src} alt={alt} className={className} />;
}
