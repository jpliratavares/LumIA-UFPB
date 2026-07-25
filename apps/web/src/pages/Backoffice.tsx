import { useState, useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { getAuthHeaders } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  LayoutDashboard,
  ArrowLeft,
  FileText,
  Database,
  Users,
  MessageCircle,
  Zap,
  BookOpen,
} from "lucide-react";

interface BackofficeStats {
  documents: {
    shared: { total: number; by_subject: Record<string, number> };
    users: {
      total: number;
      by_user: Record<string, number>;
      by_subject: Record<string, number>;
    };
    total: number;
  };
  indexing: {
    faiss_chunks_shared: number;
    faiss_chunks_users: number;
    chromadb_chunks: number;
    chromadb_collections: { name: string; chunks: number }[];
    total_chunks: number;
  };
  users: {
    count: number;
    list: string[];
    with_token_limits: number;
  };
  questions: {
    total: number;
    subjects_with_questions: number;
  };
  token_usage: {
    total_today: number;
    users_tracked: number;
  };
}

const Backoffice = () => {
  const navigate = useNavigate();
  const [data, setData] = useState<BackofficeStats | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchBackoffice = async () => {
      try {
        setIsLoading(true);
        setError(null);
        const response = await fetch("/admin/backoffice", {
          headers: getAuthHeaders(),
        });
        if (!response.ok) {
          if (response.status === 403) {
            setError("Acesso restrito a administradores ou uploaders.");
          } else {
            setError(`Erro ${response.status}: ${response.statusText}`);
          }
          setData(null);
          return;
        }
        const result = await response.json();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erro ao carregar backoffice");
        setData(null);
      } finally {
        setIsLoading(false);
      }
    };
    fetchBackoffice();
  }, []);

  const sharedSubjectEntries = useMemo(
    () => Object.entries(data?.documents.shared.by_subject ?? {}),
    [data]
  );
  const userSubjectEntries = useMemo(
    () => Object.entries(data?.documents.users.by_subject ?? {}),
    [data]
  );
  const hasDocumentSubjectEntries =
    sharedSubjectEntries.length > 0 || userSubjectEntries.length > 0;

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/dashboard")}
            className="flex items-center gap-2"
          >
            <ArrowLeft className="h-4 w-4" />
            Voltar
          </Button>
        </div>

        <div className="flex items-center gap-3">
          <LayoutDashboard className="h-8 w-8 text-primary" />
          <div>
            <h1 className="text-2xl font-bold">Backoffice LumIA</h1>
            <p className="text-sm text-muted-foreground">
              Visão geral do sistema: documentos, indexação, usuários e uso
            </p>
          </div>
        </div>

        {isLoading ? (
          <Card>
            <CardContent className="py-12 text-center text-muted-foreground">
              Carregando métricas...
            </CardContent>
          </Card>
        ) : error ? (
          <Card className="border-destructive">
            <CardContent className="py-8 text-center">
              <p className="text-destructive font-medium">{error}</p>
            </CardContent>
          </Card>
        ) : data ? (
          <div className="grid gap-6">
            {/* Cards principais */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                    <FileText className="h-4 w-4" />
                    Documentos indexados
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-3xl font-bold">{data.documents.total}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {data.documents.shared.total} compartilhados + {data.documents.users.total} por usuários
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                    <Database className="h-4 w-4" />
                    Chunks indexados
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-3xl font-bold">{data.indexing.total_chunks}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    FAISS: {data.indexing.faiss_chunks_shared + data.indexing.faiss_chunks_users} · ChromaDB: {data.indexing.chromadb_chunks}
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                    <MessageCircle className="h-4 w-4" />
                    Perguntas registradas
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-3xl font-bold">{data.questions.total}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {data.questions.subjects_with_questions} matérias com perguntas
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                    <Zap className="h-4 w-4" />
                    Uso de tokens (hoje)
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-3xl font-bold">{data.token_usage.total_today}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {data.token_usage.users_tracked} usuários monitorados
                  </p>
                </CardContent>
              </Card>
            </div>

            {/* Documentos por matéria */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <BookOpen className="h-5 w-5" />
                  Documentos por matéria
                </CardTitle>
                <p className="text-sm text-muted-foreground">
                  Compartilhados (shared) e por usuários
                </p>
              </CardHeader>
              <CardContent>
                <div className="space-y-3 max-h-64 overflow-y-auto">
                  {!hasDocumentSubjectEntries ? (
                    <p className="text-muted-foreground text-sm">Nenhum documento indexado.</p>
                  ) : (
                    <>
                      {sharedSubjectEntries.map(([subj, n]) => (
                        <div key={`shared-${subj}`} className="flex justify-between items-center py-1 border-b border-border/50">
                          <span className="font-medium">{subj}</span>
                          <Badge variant="secondary">{n} shared</Badge>
                        </div>
                      ))}
                      {userSubjectEntries.map(([subj, n]) => (
                        <div key={`user-${subj}`} className="flex justify-between items-center py-1 border-b border-border/50">
                          <span className="font-medium">{subj}</span>
                          <Badge variant="outline">{n} usuários</Badge>
                        </div>
                      ))}
                    </>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Usuários */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Users className="h-5 w-5" />
                  Usuários
                </CardTitle>
                <p className="text-sm text-muted-foreground">
                  {data.users.count} usuários com dados · {data.users.with_token_limits} com limites de tokens
                </p>
              </CardHeader>
              <CardContent>
                {data.users.list.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {data.users.list.map((u) => (
                      <Badge key={u} variant="outline">{u}</Badge>
                    ))}
                    {data.users.count > 50 && (
                      <Badge variant="secondary">+{data.users.count - 50} mais</Badge>
                    )}
                  </div>
                ) : (
                  <p className="text-muted-foreground text-sm">Nenhum usuário com dados.</p>
                )}
              </CardContent>
            </Card>

            {/* Coleções ChromaDB */}
            {data.indexing.chromadb_collections.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Coleções ChromaDB (RAG)</CardTitle>
                  <p className="text-sm text-muted-foreground">
                    {data.indexing.chromadb_collections.length} coleções
                  </p>
                </CardHeader>
                <CardContent>
                  <div className="space-y-2">
                    {data.indexing.chromadb_collections.map((c) => (
                      <div key={c.name} className="flex justify-between items-center py-1">
                        <code className="text-sm">{c.name}</code>
                        <Badge variant="secondary">{c.chunks} chunks</Badge>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
};

export default Backoffice;
