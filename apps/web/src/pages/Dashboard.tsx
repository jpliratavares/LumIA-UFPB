import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getAuthHeaders, clearAuth } from "@/lib/api";
import { formatSubjectName } from "@/lib/format";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  GraduationCap,
  BookOpen,
  Calendar,
  Bell,
  User,
  MessageSquare,
  Users,
  LogOut,
  Settings,
  BarChart3,
  LayoutDashboard,
  Lightbulb,
} from "lucide-react";

interface ChatSummary {
  chat_id: string;
  subject: string;
  message_count: number;
  preview: string;
  updated_at: number;
}

const Dashboard = () => {
  const navigate = useNavigate();
  const [materias, setMaterias] = useState<string[]>([]);
  const [recentChats, setRecentChats] = useState<ChatSummary[]>([]);
  const [userName, setUserName] = useState<string>("Usuário");
  const [userRole, setUserRole] = useState<"student" | "teacher">("student");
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

        // Verificar se há sincronização em andamento
        await waitForSync();

        // Pré-indexar matérias em background para reduzir latência do primeiro chat
        fetch("/preindex", {
          method: "POST",
          headers: getAuthHeaders(),
        }).catch(() => {
          // Silenciar erro de preindex
        });

        const response = await fetch("/subjects", {
          headers: getAuthHeaders(),
        });

        if (response.ok) {
          const data = await response.json();
          setMaterias(data.subjects || []);
          // Atualizar localStorage com dados frescos
          sessionStorage.setItem("subjects", JSON.stringify(data.subjects || []));
        } else {
          console.error("Erro ao buscar matérias:", response.status);
          // Fallback: usar localStorage se API falhar
          const storedSubjects = sessionStorage.getItem("subjects");
          if (storedSubjects) {
            setMaterias(JSON.parse(storedSubjects));
          }
        }

        const chatsResponse = await fetch("/chats", {
          headers: getAuthHeaders(false),
        });
        if (chatsResponse.ok) {
          const chats = await chatsResponse.json();
          setRecentChats(Array.isArray(chats) ? chats.slice(0, 6) : []);
        } else {
          setRecentChats([]);
        }
      } catch (error) {
        console.error("Erro ao carregar dados do usuário:", error);
        // Fallback: usar localStorage se houver erro
        const storedSubjects = sessionStorage.getItem("subjects");
        if (storedSubjects) {
          setMaterias(JSON.parse(storedSubjects));
        }
      } finally {
        setIsLoading(false);
      }
    };

    loadUserData();
  }, [navigate, waitForSync]);

  const handleLogout = () => {
    clearAuth();
    navigate("/");
  };

  const subjectCards = useMemo(
    () =>
      materias.map((subject) => ({
        subject,
        displayName: formatSubjectName(subject),
      })),
    [materias]
  );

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
              aria-label="Abrir notificações"
            >
              <Bell className="h-5 w-5" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/analytics")}
              title="Analytics"
              aria-label="Abrir analytics"
            >
              <BarChart3 className="h-5 w-5" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/suggestions")}
              title="Sugestões"
              aria-label="Abrir sugestões"
            >
              <Lightbulb className="h-5 w-5" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/backoffice")}
              title="Backoffice"
              aria-label="Abrir backoffice"
            >
              <LayoutDashboard className="h-5 w-5" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/admin")}
              title="Admin"
              aria-label="Abrir administração"
            >
              <Settings className="h-5 w-5" />
            </Button>
            <div className="hidden md:flex items-center gap-2 text-primary-foreground">
              <div className="bg-primary-foreground/20 p-1.5 rounded-full">
                <User className="h-4 w-4" />
              </div>
              <span className="text-sm font-medium">{userName}</span>
              <Badge variant="secondary" className="text-xs">
                {userRole === "teacher" ? "Docente" : "Discente"}
              </Badge>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={handleLogout}
              title="Sair"
              aria-label="Sair"
            >
              <LogOut className="h-5 w-5" />
            </Button>
          </div>
        </div>
      </header>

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
                {recentChats.length > 0 && (
                  <section className="mb-8">
                    <div className="mb-3">
                      <h3 className="font-display text-lg font-semibold text-foreground">
                        Histórico recente
                      </h3>
                      <p className="text-sm text-muted-foreground">
                        Continue uma conversa anterior.
                      </p>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                      {recentChats.map((chat) => {
                        const displayName = formatSubjectName(chat.subject);
                        return (
                          <Link
                            key={chat.chat_id}
                            to={`/chat/${encodeURIComponent(chat.subject)}?chatId=${encodeURIComponent(chat.chat_id)}`}
                            className="rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                            aria-label={`Continuar conversa de ${displayName}`}
                          >
                            <Card className="h-full transition-colors hover:bg-muted/50">
                              <CardContent className="p-4">
                                <div className="flex items-start justify-between gap-3">
                                  <div className="min-w-0">
                                    <p className="font-medium text-foreground truncate">
                                      {displayName}
                                    </p>
                                    <p className="text-sm text-muted-foreground line-clamp-2 mt-1">
                                      {chat.preview || "Conversa sem mensagens"}
                                    </p>
                                  </div>
                                  <Badge variant="outline" className="shrink-0">
                                    {chat.message_count}
                                  </Badge>
                                </div>
                              </CardContent>
                            </Card>
                          </Link>
                        );
                      })}
                    </div>
                  </section>
                )}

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
                    <Button
                      className="mt-6"
                      onClick={() => navigate("/sigaa-sync")}
                    >
                      Sincronizar SIGAA
                    </Button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                    {subjectCards.map(({ subject, displayName }, index) => (
                    <Link
                      key={index}
                      to={`/chat/${encodeURIComponent(subject)}`}
                      className="group block rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 animate-slide-up"
                      style={{ animationDelay: `${index * 0.1}s` }}
                      aria-label={`Abrir chat de ${displayName}`}
                    >
                      <Card className="h-full border-0 shadow-card transition-all duration-300 group-hover:shadow-card-hover group-hover:-translate-y-1">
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
                              title={subject}
                            >
                              {displayName}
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
                    </Link>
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
    </div>
  );
};

export default Dashboard;
