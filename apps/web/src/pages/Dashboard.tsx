import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getAuthHeaders, clearAuth, fetchUserPermissions, updateTestMode, SubjectInfo, UserPermissions } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  GraduationCap,
  BookOpen,
  Calendar,
  Bell,
  User,
  MessageSquare,
  Clock,
  Users,
  LogOut,
  Settings,
  BarChart3,
  LayoutDashboard,
  Lightbulb,
  FlaskConical,
} from "lucide-react";

import { formatSubjectName } from "@/lib/format";

const Dashboard = () => {
  const navigate = useNavigate();
  const [materias, setMaterias] = useState<SubjectInfo[]>([]);
  const [userName, setUserName] = useState<string>("Usuário");
  const [userRole, setUserRole] = useState<"student" | "teacher">("student");
  const [permissions, setPermissions] = useState<UserPermissions | null>(null);
  const [isTestModeOpen, setIsTestModeOpen] = useState(false);
  const [testModeSubjects, setTestModeSubjects] = useState<SubjectInfo[]>([]);
  const [selectedTestSubjectId, setSelectedTestSubjectId] = useState("");
  const [isSavingTestMode, setIsSavingTestMode] = useState(false);
  const [testModeError, setTestModeError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncProgress, setSyncProgress] = useState(0);
  const [syncMessage, setSyncMessage] = useState("");

  // Função para verificar status da sincronização
  const checkSyncStatus = useCallback(async (): Promise<boolean> => {
    try {
      const response = await fetch("/api/sigaa/sync/status", {
        headers: getAuthHeaders(false),
      });

      if (response.ok) {
        const status = await response.json();
        
        if (status.status === "running") {
          setIsSyncing(true);
          setSyncProgress(Math.round(status.progress * 100));
          setSyncMessage(status.message || `Processando ${status.processed_courses}/${status.total_courses} matérias...`);
          return false; // Ainda sincronizando
        } else if (status.status === "completed") {
          setIsSyncing(false);
          return true; // Sincronização completa
        } else if (status.status === "error") {
          setIsSyncing(false);
          console.error("Erro na sincronização:", status.error);
          return true; // Parar polling mesmo com erro
        }
      }
      return true; // Se não conseguir verificar, assume que terminou
    } catch (error) {
      console.error("Erro ao verificar status de sincronização:", error);
      return true;
    }
  }, []);

  // Função para aguardar sincronização terminar
  const waitForSync = useCallback(async () => {
    const maxAttempts = 60; // 60 tentativas = 1 minuto
    let attempts = 0;

    while (attempts < maxAttempts) {
      const syncCompleted = await checkSyncStatus();
      
      if (syncCompleted) {
        break;
      }

      // Aguardar 1 segundo antes de verificar novamente
      await new Promise(resolve => setTimeout(resolve, 1000));
      attempts++;
    }

    // Sincronização terminou ou timeout
    setIsSyncing(false);
  }, [checkSyncStatus]);

  const loadMaterias = useCallback(async () => {
    const response = await fetch("/subjects", {
      headers: getAuthHeaders(),
    });

    if (response.ok) {
      const data = await response.json();
      const subjects: SubjectInfo[] = (data.subjects || []).map((item: SubjectInfo) => ({
        id: item.id,
        name: item.name,
        raw: item.raw ?? null,
      }));
      setMaterias(subjects);
      sessionStorage.setItem("subjects", JSON.stringify(subjects));
      return subjects;
    }

    const storedSubjects = sessionStorage.getItem("subjects");
    if (storedSubjects) {
      const parsed = JSON.parse(storedSubjects) as SubjectInfo[];
      setMaterias(parsed);
      return parsed;
    }
    return [];
  }, []);

  const openTestModeDialog = async () => {
    setTestModeError("");
    setIsTestModeOpen(true);

    try {
      const response = await fetch("/subjects?all_subjects=true", {
        headers: getAuthHeaders(),
      });
      if (!response.ok) {
        throw new Error("Não foi possível carregar as matérias.");
      }
      const data = await response.json();
      const subjects: SubjectInfo[] = data.subjects || [];
      setTestModeSubjects(subjects);
      setSelectedTestSubjectId(
        permissions?.test_mode_subject_id || subjects[0]?.id || ""
      );
    } catch (error) {
      setTestModeError(
        error instanceof Error ? error.message : "Erro ao carregar matérias."
      );
    }
  };

  const handleActivateTestMode = async () => {
    if (!selectedTestSubjectId) {
      setTestModeError("Selecione uma matéria.");
      return;
    }

    try {
      setIsSavingTestMode(true);
      setTestModeError("");
      await updateTestMode(true, selectedTestSubjectId);
      const perms = await fetchUserPermissions();
      if (perms) setPermissions(perms);
      await loadMaterias();
      setIsTestModeOpen(false);
    } catch (error) {
      setTestModeError(
        error instanceof Error ? error.message : "Erro ao ativar modo de teste."
      );
    } finally {
      setIsSavingTestMode(false);
    }
  };

  const handleDeactivateTestMode = async () => {
    try {
      setIsSavingTestMode(true);
      setTestModeError("");
      await updateTestMode(false);
      const perms = await fetchUserPermissions();
      if (perms) setPermissions(perms);
      await loadMaterias();
      setIsTestModeOpen(false);
    } catch (error) {
      setTestModeError(
        error instanceof Error ? error.message : "Erro ao desativar modo de teste."
      );
    } finally {
      setIsSavingTestMode(false);
    }
  };

  useEffect(() => {
    const loadUserData = async () => {
      try {
        setIsLoading(true);
        
        const userId = sessionStorage.getItem("user_id");
        const token = sessionStorage.getItem("token");
        if (!userId && !token) {
          console.error("User ID não encontrado, redirecionando para login");
          navigate("/");
          return;
        }

        // Carregar nome do usuário do localStorage
        const storedUserName = sessionStorage.getItem("user_name");
        if (storedUserName) {
          setUserName(storedUserName);
        }
        const storedUserRole = sessionStorage.getItem("user_role");
        if (storedUserRole === "teacher" || storedUserRole === "student") {
          setUserRole(storedUserRole);
        }

        // Aquecer modelo/FAISS em background
        // TODO: Desabilitado temporariamente - conflitando com preindex
        // fetch("/warmup", { method: "POST" }).catch(() => {
        //   // Silenciar erro de warmup
        // });

        const perms = await fetchUserPermissions();
        if (perms) {
          setPermissions(perms);
          setUserRole(perms.role);
        }
        await waitForSync();

        // Pré-indexar matérias em background para reduzir latência do primeiro chat
        fetch("/preindex", {
          method: "POST",
          headers: getAuthHeaders(),
        }).catch(() => {
          // Silenciar erro de preindex
        });

        await loadMaterias();
      } catch (error) {
        console.error("Erro ao carregar dados do usuário:", error);
        const storedSubjects = sessionStorage.getItem("subjects");
        if (storedSubjects) {
          setMaterias(JSON.parse(storedSubjects));
        }
      } finally {
        setIsLoading(false);
      }
    };

    loadUserData();
  }, [navigate, waitForSync, loadMaterias]);

  const handleMateriaClick = (subject: SubjectInfo) => {
    navigate(`/chat/${encodeURIComponent(subject.id)}`);
  };

  const handleLogout = () => {
    clearAuth();
    navigate("/");
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Header */}
      <header className="bg-primary py-3 px-6 shadow-md sticky top-0 z-50">
        <div className="container mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="bg-primary-foreground/10 p-2 rounded-lg">
              <GraduationCap className="h-6 w-6 text-primary-foreground" />
            </div>
            <div>
              <h1 className="font-display text-lg font-bold text-primary-foreground">
                SIGAA
              </h1>
              <p className="text-primary-foreground/70 text-xs hidden sm:block">
                UFPB
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-4">
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
            >
              <Bell className="h-5 w-5" />
            </Button>
            {permissions?.can_view_analytics && (
              <Button
                variant="ghost"
                size="icon"
                className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
                onClick={() => navigate("/analytics")}
                title="Analytics"
              >
                <BarChart3 className="h-5 w-5" />
              </Button>
            )}
            {permissions?.can_view_analytics && (
              <Button
                variant="ghost"
                size="icon"
                className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
                onClick={() => navigate("/suggestions")}
                title="Sugestões"
              >
                <Lightbulb className="h-5 w-5" />
              </Button>
            )}
            {permissions?.can_manage_platform && (
              <Button
                variant="ghost"
                size="icon"
                className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
                onClick={() => navigate("/backoffice")}
                title="Backoffice"
              >
                <LayoutDashboard className="h-5 w-5" />
              </Button>
            )}
            {permissions?.can_upload_content && (
              <Button
                variant="ghost"
                size="icon"
                className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
                onClick={() => navigate("/admin")}
                title={permissions.can_manage_platform ? "Administração" : "Enviar conteúdos"}
              >
                <Settings className="h-5 w-5" />
              </Button>
            )}
            {permissions?.can_use_test_mode && (
              <Button
                variant="outline"
                size="sm"
                className="border-amber-400/60 bg-amber-500/10 text-primary-foreground hover:bg-amber-500/20 hover:text-primary-foreground gap-1.5"
                onClick={openTestModeDialog}
                title="Modo de teste"
              >
                <FlaskConical className="h-4 w-4" />
                <span className="hidden sm:inline">Modo de teste</span>
              </Button>
            )}
            <div className="hidden md:flex items-center gap-2 text-primary-foreground">
              <div className="bg-primary-foreground/20 p-1.5 rounded-full">
                <User className="h-4 w-4" />
              </div>
              <span className="text-sm font-medium">{userName}</span>
              <Badge variant="secondary" className="text-xs">
                {permissions?.role === "teacher" ? "Docente" : "Discente"}
              </Badge>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={handleLogout}
              title="Sair"
            >
              <LogOut className="h-5 w-5" />
            </Button>
          </div>
        </div>
      </header>

      {permissions?.test_mode_enabled && (
        <div className="bg-amber-500/15 border-b border-amber-500/30 px-6 py-2">
          <div className="container mx-auto flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-amber-900 dark:text-amber-200">
              <FlaskConical className="inline h-4 w-4 mr-1.5 -mt-0.5" />
              Modo de teste ativo:{" "}
              <strong>
                {formatSubjectName(
                  permissions.test_mode_subject_name ||
                    permissions.test_mode_subject_id ||
                    "matéria selecionada"
                )}
              </strong>
              . Apenas esta matéria está visível.
            </p>
            <Button
              variant="outline"
              size="sm"
              className="border-amber-500/40 text-amber-900 dark:text-amber-200 hover:bg-amber-500/10"
              onClick={openTestModeDialog}
            >
              Alterar
            </Button>
          </div>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="bg-card border-b border-border">
        <div className="container mx-auto">
          <Tabs defaultValue="materias" className="w-full">
            <TabsList className="h-12 bg-transparent border-0 rounded-none gap-0 w-full justify-start overflow-x-auto">
              <TabsTrigger
                value="materias"
                className="h-12 px-6 rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:text-primary font-medium"
              >
                <BookOpen className="h-4 w-4 mr-2" />
                Minhas Matérias
              </TabsTrigger>
              <TabsTrigger
                value="calendario"
                className="h-12 px-6 rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:text-primary font-medium"
              >
                <Calendar className="h-4 w-4 mr-2" />
                Calendário
              </TabsTrigger>
              <TabsTrigger
                value="notas"
                className="h-12 px-6 rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:text-primary font-medium"
              >
                <Users className="h-4 w-4 mr-2" />
                Notas
              </TabsTrigger>
            </TabsList>

            <TabsContent value="materias" className="mt-0">
              {/* Main Content */}
              <main className="container mx-auto py-8 px-4">
                <div className="mb-8">
                  <h2 className="font-display text-2xl font-bold text-foreground mb-2">
                    Selecione uma Matéria
                  </h2>
                  <p className="text-muted-foreground">
                    Escolha uma disciplina para conversar com o LumIA
                  </p>
                </div>

                {/* Grid de Matérias */}
                {isLoading || isSyncing ? (
                  <div className="text-center py-16">
                    <div className="inline-flex flex-col items-center gap-4">
                      <div className="w-12 h-12 border-4 border-primary border-t-transparent rounded-full animate-spin" />
                      <div className="text-center">
                        <p className="text-lg font-medium text-foreground">
                          {isSyncing ? "Sincronizando suas matérias do SIGAA..." : "Carregando suas matérias..."}
                        </p>
                        {isSyncing && (
                          <>
                            <div className="mt-4 w-64 mx-auto bg-muted rounded-full h-2 overflow-hidden">
                              <div 
                                className="bg-primary h-full transition-all duration-300"
                                style={{ width: `${syncProgress}%` }}
                              />
                            </div>
                            <p className="text-sm text-muted-foreground mt-2">
                              {syncMessage || `${syncProgress}% concluído`}
                            </p>
                            <p className="text-xs text-muted-foreground mt-1">
                              Aguarde, isso pode levar alguns minutos...
                            </p>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                ) : materias.length === 0 ? (
                  <div className="text-center py-16 text-muted-foreground">
                    <BookOpen className="h-16 w-16 mx-auto mb-4 opacity-50" />
                    <p className="text-lg font-medium">Nenhuma matéria encontrada</p>
                    <p className="text-sm mt-2">
                      Faça login no SIGAA para sincronizar suas matérias
                    </p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {materias.map((subject, index) => (
                    <Card
                      key={subject.id}
                      className="group cursor-pointer border-0 shadow-card hover:shadow-card-hover transition-all duration-300 hover:-translate-y-1 animate-slide-up"
                      style={{ animationDelay: `${index * 0.1}s` }}
                      onClick={() => handleMateriaClick(subject)}
                    >
                      <CardHeader className="pb-3">
                        <div className="flex items-start justify-between">
                          <div className="bg-blue-500 p-2.5 rounded-lg">
                            <BookOpen className="h-5 w-5 text-white" />
                          </div>
                          <Badge variant="secondary" className="text-xs font-medium">
                            2025.1
                          </Badge>
                        </div>
                        <div className="mt-3">
                          <CardTitle
                            className="text-lg font-display mt-1 leading-snug group-hover:text-primary transition-colors break-words"
                            title={subject.name}
                          >
                            {formatSubjectName(subject.name)}
                          </CardTitle>
                        </div>
                      </CardHeader>
                      <CardContent>
                        <div className="mt-4 pt-4 border-t border-border">
                          <div className="flex items-center justify-between">
                            <span className="text-sm font-medium text-primary">
                              Abrir Chat IA
                            </span>
                            <MessageSquare className="h-4 w-4 text-primary group-hover:translate-x-1 transition-transform" />
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                    ))}
                  </div>
                )}
              </main>
            </TabsContent>

            <TabsContent value="calendario" className="mt-0">
              <main className="container mx-auto py-8 px-4">
                <div className="text-center py-16 text-muted-foreground">
                  <Calendar className="h-16 w-16 mx-auto mb-4 opacity-50" />
                  <p className="text-lg font-medium">Calendário Acadêmico</p>
                  <p className="text-sm">Em breve...</p>
                </div>
              </main>
            </TabsContent>

            <TabsContent value="notas" className="mt-0">
              <main className="container mx-auto py-8 px-4">
                <div className="text-center py-16 text-muted-foreground">
                  <Users className="h-16 w-16 mx-auto mb-4 opacity-50" />
                  <p className="text-lg font-medium">Histórico de Notas</p>
                  <p className="text-sm">Em breve...</p>
                </div>
              </main>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      <Dialog open={isTestModeOpen} onOpenChange={setIsTestModeOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FlaskConical className="h-5 w-5 text-amber-600" />
              Modo de teste
            </DialogTitle>
            <DialogDescription>
              Selecione uma matéria para exibir somente ela no dashboard, chat e
              administração. As demais ficam ocultas até desativar.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-2">
            {permissions?.test_mode_enabled && (
              <div className="rounded-md bg-amber-500/10 border border-amber-500/30 px-3 py-2 text-sm">
                Ativo:{" "}
                <strong>
                  {formatSubjectName(
                    permissions.test_mode_subject_name ||
                      permissions.test_mode_subject_id ||
                      ""
                  )}
                </strong>
              </div>
            )}

            <div className="space-y-2">
              <label htmlFor="test-mode-subject" className="text-sm font-medium">
                Matéria
              </label>
              <select
                id="test-mode-subject"
                value={selectedTestSubjectId}
                onChange={(e) => setSelectedTestSubjectId(e.target.value)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                disabled={testModeSubjects.length === 0 || isSavingTestMode}
              >
                {testModeSubjects.length === 0 ? (
                  <option value="">Carregando matérias...</option>
                ) : (
                  testModeSubjects.map((subject) => (
                    <option key={subject.id} value={subject.id}>
                      {formatSubjectName(subject.name)}
                    </option>
                  ))
                )}
              </select>
            </div>

            {testModeError && (
              <p className="text-sm text-destructive">{testModeError}</p>
            )}
          </div>

          <DialogFooter className="flex-col sm:flex-row gap-2">
            {permissions?.test_mode_enabled && (
              <Button
                variant="outline"
                onClick={handleDeactivateTestMode}
                disabled={isSavingTestMode}
                className="sm:mr-auto"
              >
                Desativar
              </Button>
            )}
            <Button
              variant="ghost"
              onClick={() => setIsTestModeOpen(false)}
              disabled={isSavingTestMode}
            >
              Cancelar
            </Button>
            <Button
              onClick={handleActivateTestMode}
              disabled={isSavingTestMode || !selectedTestSubjectId}
            >
              {isSavingTestMode ? "Salvando..." : "Ativar modo de teste"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default Dashboard;
