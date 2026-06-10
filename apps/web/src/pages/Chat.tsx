import { useState, useRef, useEffect, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getAuthHeaders, getStoredSubjects } from "@/lib/api";
import { formatFileName, formatSubjectName } from "@/lib/format";
import { MessageContent } from "@/components/MessageContent";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  GraduationCap,
  ArrowLeft,
  Send,
  FileText,
  Bot,
  User,
  Sparkles,
  Plus,
  MessageSquare,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";

interface Message {
  id: number;
  type: "user" | "ai";
  content: string;
  timestamp: Date;
  sources?: string[];
  model?: string;
}

interface Material {
  id: number;
  nome: string;
  tipo: string;
}

interface UploadedFile {
  nome?: string;
  name?: string;
  tipo?: string;
  file_type?: string;
}

interface ChatSummary {
  chat_id: string;
  subject: string;
  title: string;
  message_count: number;
  updated_at: string | null;
}

interface StoredMessage {
  role: "user" | "assistant";
  content: string;
}

interface ChatDetail {
  chat_id: string;
  subject: string;
  title: string;
  messages: StoredMessage[];
  updated_at: string | null;
}

interface MessageResponse {
  answer: string;
  hits: Array<{
    text: string;
    source: string;
    score: number;
  }>;
  log?: string;
  model?: string;
}

const buildWelcomeMessage = (displaySubjectName: string): Message => ({
  id: 1,
  type: "ai",
  content: `Olá! Sou o LumIA, assistente de **${displaySubjectName}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
  timestamp: new Date(),
});

const mapStoredMessages = (
  stored: StoredMessage[],
  displaySubjectName: string
): Message[] => {
  if (!stored.length) {
    return [buildWelcomeMessage(displaySubjectName)];
  }

  return stored.map((message, index) => ({
    id: index + 1,
    type: message.role === "user" ? "user" : "ai",
    content: message.content,
    timestamp: new Date(),
  }));
};

const formatChatDate = (value: string | null) => {
  if (!value) return "Sem data";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Sem data";
  return date.toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
};

const Chat = () => {
  const { subject: subjectParam, chatId: chatIdParam } = useParams();
  const navigate = useNavigate();
  const subjectId = decodeURIComponent(subjectParam || "");
  const storedSubject = getStoredSubjects().find((item) => item.id === subjectId);
  const subjectName = storedSubject?.name || subjectId.replace(/_/g, " ");
  const displaySubjectName = formatSubjectName(subjectName);
  const subjectForApi = subjectId;

  const [userName, setUserName] = useState<string>("Usuário");
  const [messages, setMessages] = useState<Message[]>([
    buildWelcomeMessage(displaySubjectName),
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [materiais, setMateriais] = useState<Material[]>([]);
  const [isLoadingMateriais, setIsLoadingMateriais] = useState(true);
  const [chatId, setChatId] = useState<string | null>(chatIdParam || null);
  const [chatSessions, setChatSessions] = useState<ChatSummary[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [isLoadingChat, setIsLoadingChat] = useState(false);
  const [isCreatingChat, setIsCreatingChat] = useState(false);
  const [isMaterialsOpen, setIsMaterialsOpen] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const storedUserName = sessionStorage.getItem("user_name");
    if (storedUserName) {
      setUserName(storedUserName);
    }
  }, []);

  useEffect(() => {
    const loadMateriais = async () => {
      try {
        setIsLoadingMateriais(true);

        const userId = sessionStorage.getItem("user_id");
        if (!userId) {
          setIsLoadingMateriais(false);
          return;
        }

        const filesResponse = await fetch(
          `/subjects/${encodeURIComponent(subjectForApi)}/files`,
          { headers: getAuthHeaders() }
        );

        if (!filesResponse.ok) {
          setMateriais([]);
          return;
        }

        const data = await filesResponse.json();
        const files: UploadedFile[] = data.files || [];

        setMateriais(
          files.map((file, index) => ({
            id: index + 1,
            nome: file.nome || file.name || "Arquivo",
            tipo: (file.tipo || file.file_type || "PDF").toUpperCase(),
          }))
        );
      } catch (error) {
        console.error("Erro ao carregar materiais:", error);
        setMateriais([]);
      } finally {
        setIsLoadingMateriais(false);
      }
    };

    loadMateriais();
  }, [subjectForApi]);

  const loadChatHistory = useCallback(async () => {
    try {
      setIsLoadingHistory(true);
      const response = await fetch(
        `/chat?subject=${encodeURIComponent(subjectForApi)}`,
        { headers: getAuthHeaders() }
      );

      if (!response.ok) {
        setChatSessions([]);
        return [];
      }

      const data = await response.json();
      const chats: ChatSummary[] = data.chats || [];
      setChatSessions(chats);
      return chats;
    } catch (error) {
      console.error("Erro ao carregar histórico de chats:", error);
      setChatSessions([]);
      return [];
    } finally {
      setIsLoadingHistory(false);
    }
  }, [subjectForApi]);

  const loadChatDetail = useCallback(
    async (targetChatId: string) => {
      try {
        setIsLoadingChat(true);
        const response = await fetch(`/chat/${targetChatId}`, {
          headers: getAuthHeaders(),
        });

        if (!response.ok) {
          throw new Error(`Erro ao carregar chat: ${response.status}`);
        }

        const chatData: ChatDetail = await response.json();
        setChatId(chatData.chat_id);
        setMessages(mapStoredMessages(chatData.messages, displaySubjectName));
      } catch (error) {
        console.error("Erro ao carregar conversa:", error);
        setMessages([
          {
            id: 1,
            type: "ai",
            content:
              "Não foi possível carregar esta conversa. Tente selecionar outra ou iniciar uma nova.",
            timestamp: new Date(),
          },
        ]);
      } finally {
        setIsLoadingChat(false);
      }
    },
    [displaySubjectName]
  );

  const createNewChat = useCallback(async () => {
    try {
      setIsCreatingChat(true);
      const response = await fetch("/chat", {
        method: "POST",
        headers: getAuthHeaders(),
        body: JSON.stringify({ subject: subjectId }),
      });

      if (!response.ok) {
        throw new Error(`Erro ao criar chat: ${response.status}`);
      }

      const chatData = await response.json();
      await loadChatHistory();
      setChatId(chatData.chat_id);
      setMessages([buildWelcomeMessage(displaySubjectName)]);
      navigate(
        `/chat/${encodeURIComponent(subjectId)}/${chatData.chat_id}`,
        { replace: true }
      );
    } catch (error) {
      console.error("Erro ao criar nova conversa:", error);
    } finally {
      setIsCreatingChat(false);
    }
  }, [displaySubjectName, loadChatHistory, navigate, subjectId]);

  useEffect(() => {
    const initialize = async () => {
      const history = await loadChatHistory();

      if (chatIdParam) {
        await loadChatDetail(chatIdParam);
        return;
      }

      if (history.length > 0) {
        navigate(
          `/chat/${encodeURIComponent(subjectId)}/${history[0].chat_id}`,
          { replace: true }
        );
        return;
      }

      setChatId(null);
      setMessages([buildWelcomeMessage(displaySubjectName)]);
    };

    initialize();
  }, [
    chatIdParam,
    displaySubjectName,
    loadChatDetail,
    loadChatHistory,
    navigate,
    subjectId,
  ]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSelectChat = (targetChatId: string) => {
    if (targetChatId === chatId) return;
    navigate(`/chat/${encodeURIComponent(subjectId)}/${targetChatId}`);
  };

  const handleSendMessage = async () => {
    if (!inputValue.trim()) return;

    let activeChatId = chatId;

    if (!activeChatId) {
      try {
        setIsCreatingChat(true);
        const response = await fetch("/chat", {
          method: "POST",
          headers: getAuthHeaders(),
          body: JSON.stringify({ subject: subjectId }),
        });

        if (!response.ok) {
          throw new Error(`Erro ao criar chat: ${response.status}`);
        }

        const chatData = await response.json();
        activeChatId = chatData.chat_id;
        setChatId(activeChatId);
        navigate(
          `/chat/${encodeURIComponent(subjectId)}/${activeChatId}`,
          { replace: true }
        );
        await loadChatHistory();
      } catch (error) {
        console.error("Erro ao criar conversa:", error);
        return;
      } finally {
        setIsCreatingChat(false);
      }
    }

    const userMessage: Message = {
      id: messages.length + 1,
      type: "user",
      content: inputValue,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    const currentInput = inputValue;
    setInputValue("");
    setIsTyping(true);

    try {
      const response = await fetch(`/chat/${activeChatId}/message`, {
        method: "POST",
        headers: getAuthHeaders(),
        body: JSON.stringify({ message: currentInput }),
      });

      if (!response.ok) {
        throw new Error(`Erro na resposta da IA: ${response.status}`);
      }

      const messageData: MessageResponse = await response.json();
      const sources = messageData.hits?.map((hit) => hit.source) || [];

      setMessages((prev) => [
        ...prev,
        {
          id: prev.length + 1,
          type: "ai",
          content: messageData.answer,
          timestamp: new Date(),
          sources: sources.length > 0 ? [...new Set(sources)] : undefined,
          model: messageData.model,
        },
      ]);
      await loadChatHistory();
    } catch (error) {
      console.error("Erro ao enviar mensagem:", error);

      setMessages((prev) => [
        ...prev,
        {
          id: prev.length + 1,
          type: "ai",
          content:
            "Desculpe, ocorreu um erro ao processar sua mensagem. Tente novamente.",
          timestamp: new Date(),
        },
      ]);
    } finally {
      setIsTyping(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const isBusy = isTyping || isLoadingChat || isCreatingChat;

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <header className="bg-primary py-3 px-4 shadow-md sticky top-0 z-50">
        <div className="container mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/dashboard")}
            >
              <ArrowLeft className="h-5 w-5" />
            </Button>
            <div className="bg-blue-500 p-2 rounded-lg">
              <GraduationCap className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="font-display text-base font-bold text-primary-foreground">
                {displaySubjectName}
              </h1>
              <p className="text-primary-foreground/70 text-xs">LumIA</p>
            </div>
          </div>
          <Badge
            variant="secondary"
            className="bg-primary-foreground/20 text-primary-foreground border-0"
          >
            {isLoadingChat || isCreatingChat ? (
              <>
                <div className="w-3 h-3 border border-white border-t-transparent rounded-full animate-spin mr-1" />
                Carregando...
              </>
            ) : (
              <>
                <Sparkles className="h-3 w-3 mr-1" />
                IA Ativa
              </>
            )}
          </Badge>
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside
          className={`hidden lg:flex border-r border-border bg-card flex-col shrink-0 transition-[width] duration-200 ${
            isMaterialsOpen ? "w-72" : "w-12"
          }`}
        >
          <div
            className={`border-b border-border flex items-center ${
              isMaterialsOpen ? "p-4 justify-between gap-2" : "py-4 justify-center"
            }`}
          >
            {isMaterialsOpen && (
              <h3 className="font-display font-semibold text-foreground truncate">
                Materiais indexados
              </h3>
            )}
            <Button
              variant="ghost"
              size="icon"
              className="shrink-0 h-8 w-8"
              onClick={() => setIsMaterialsOpen((open) => !open)}
              title={isMaterialsOpen ? "Recolher materiais" : "Mostrar materiais"}
              aria-label={isMaterialsOpen ? "Recolher materiais" : "Mostrar materiais"}
            >
              {isMaterialsOpen ? (
                <ChevronLeft className="h-4 w-4" />
              ) : (
                <ChevronRight className="h-4 w-4" />
              )}
            </Button>
          </div>

          {isMaterialsOpen && (
            <ScrollArea className="flex-1 p-4">
              <div className="space-y-2">
                {isLoadingMateriais ? (
                  <div className="text-center py-8">
                    <div className="inline-flex items-center gap-2 text-muted-foreground">
                      <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                      Carregando materiais...
                    </div>
                  </div>
                ) : materiais.length === 0 ? (
                  <div className="text-center py-8">
                    <FileText className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
                    <p className="text-muted-foreground">
                      Nenhum material encontrado para esta matéria.
                    </p>
                  </div>
                ) : (
                  materiais.map((material) => (
                    <Card
                      key={material.id}
                      className="p-3 hover:bg-muted/50 cursor-pointer transition-colors"
                    >
                      <div className="flex items-start gap-3">
                        <div className="bg-destructive/10 p-2 rounded">
                          <FileText className="h-4 w-4 text-destructive" />
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-foreground truncate">
                            {formatFileName(material.nome)}
                          </p>
                          <p className="text-xs text-muted-foreground">{material.tipo}</p>
                        </div>
                      </div>
                    </Card>
                  ))
                )}
              </div>
            </ScrollArea>
          )}
        </aside>

        <aside className="hidden md:flex w-72 border-r border-border bg-card flex-col">
          <div className="p-4 border-b border-border flex items-center justify-between gap-2">
            <h3 className="font-display font-semibold text-foreground">Conversas</h3>
            <Button
              size="sm"
              onClick={createNewChat}
              disabled={isCreatingChat}
              className="h-8"
            >
              <Plus className="h-4 w-4 mr-1" />
              Nova
            </Button>
          </div>

          <ScrollArea className="flex-1 p-3">
            {isLoadingHistory ? (
              <div className="text-center py-8 text-muted-foreground text-sm">
                Carregando histórico...
              </div>
            ) : chatSessions.length === 0 ? (
              <div className="text-center py-8 px-2">
                <MessageSquare className="h-10 w-10 mx-auto text-muted-foreground/50 mb-3" />
                <p className="text-sm text-muted-foreground">
                  Nenhuma conversa ainda. Clique em Nova para começar.
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                {chatSessions.map((session) => (
                  <button
                    key={session.chat_id}
                    type="button"
                    onClick={() => handleSelectChat(session.chat_id)}
                    className={`w-full text-left rounded-lg border p-3 transition-colors ${
                      chatId === session.chat_id
                        ? "border-primary bg-primary/5"
                        : "border-border hover:bg-muted/50"
                    }`}
                  >
                    <p className="text-sm font-medium text-foreground line-clamp-2">
                      {session.title}
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      {formatChatDate(session.updated_at)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {session.message_count} mensagem
                      {session.message_count === 1 ? "" : "s"}
                    </p>
                  </button>
                ))}
              </div>
            )}
          </ScrollArea>
        </aside>

        <div className="flex-1 flex flex-col min-h-0">
          <div className="md:hidden border-b border-border bg-card p-3 flex gap-2 overflow-x-auto">
            <Button
              size="sm"
              variant="outline"
              onClick={createNewChat}
              disabled={isCreatingChat}
            >
              <Plus className="h-4 w-4 mr-1" />
              Nova conversa
            </Button>
            {chatSessions.slice(0, 4).map((session) => (
              <Button
                key={session.chat_id}
                size="sm"
                variant={chatId === session.chat_id ? "default" : "outline"}
                onClick={() => handleSelectChat(session.chat_id)}
                className="whitespace-nowrap"
              >
                {session.title.slice(0, 24)}
                {session.title.length > 24 ? "..." : ""}
              </Button>
            ))}
          </div>

          <ScrollArea className="flex-1 p-4">
            <div className="container max-w-3xl mx-auto space-y-4">
              {!chatId && !isLoadingHistory && chatSessions.length === 0 && (
                <Card className="p-6 text-center">
                  <MessageSquare className="h-10 w-10 mx-auto text-muted-foreground/50 mb-3" />
                  <p className="text-muted-foreground mb-4">
                    Inicie uma nova conversa ou envie a primeira mensagem abaixo.
                  </p>
                  <Button onClick={createNewChat} disabled={isCreatingChat}>
                    <Plus className="h-4 w-4 mr-2" />
                    Nova conversa
                  </Button>
                </Card>
              )}

              {messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex gap-3 animate-fade-in ${
                    message.type === "user" ? "flex-row-reverse" : ""
                  }`}
                >
                  <div
                    className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
                      message.type === "user"
                        ? "bg-primary"
                        : "bg-ufpb-light-blue"
                    }`}
                  >
                    {message.type === "user" ? (
                      <User className="h-4 w-4 text-primary-foreground" />
                    ) : (
                      <Bot className="h-4 w-4 text-primary" />
                    )}
                  </div>
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-3 ${
                      message.type === "user"
                        ? "bg-primary text-primary-foreground rounded-tr-md"
                        : "bg-card border border-border rounded-tl-md shadow-sm"
                    }`}
                  >
                    {message.type === "ai" ? (
                      <MessageContent content={message.content} />
                    ) : (
                      <p className="text-sm whitespace-pre-wrap leading-relaxed">
                        {message.content}
                      </p>
                    )}
                    {message.type === "ai" &&
                      message.sources &&
                      message.sources.length > 0 && (
                        <div className="mt-3 pt-3 border-t border-border/50">
                          <p className="text-xs text-muted-foreground mb-2">
                            <Sparkles className="h-3 w-3 inline mr-1" />
                            Fontes consultadas:
                          </p>
                          <div className="flex flex-wrap gap-1">
                            {message.sources.map((source, index) => (
                              <Badge
                                key={index}
                                variant="outline"
                                className="text-xs bg-muted/50"
                              >
                                {formatFileName(source)}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      )}
                    <div className="flex items-center justify-between gap-2 mt-2">
                      <p
                        className={`text-xs ${
                          message.type === "user"
                            ? "text-primary-foreground/70"
                            : "text-muted-foreground"
                        }`}
                      >
                        {message.timestamp.toLocaleTimeString("pt-BR", {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </p>
                      {message.type === "ai" && message.model && (
                        <p className="text-xs text-muted-foreground/60 italic">
                          via {message.model}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              ))}

              {isTyping && (
                <div className="flex gap-3 animate-fade-in">
                  <div className="flex-shrink-0 w-8 h-8 rounded-full bg-ufpb-light-blue flex items-center justify-center">
                    <Bot className="h-4 w-4 text-primary" />
                  </div>
                  <div className="bg-card border border-border rounded-2xl rounded-tl-md px-4 py-3 shadow-sm">
                    <div className="flex flex-col gap-2">
                      <div className="flex gap-1">
                        <span className="w-2 h-2 bg-muted-foreground/50 rounded-full animate-pulse-soft" />
                        <span
                          className="w-2 h-2 bg-muted-foreground/50 rounded-full animate-pulse-soft"
                          style={{ animationDelay: "0.2s" }}
                        />
                        <span
                          className="w-2 h-2 bg-muted-foreground/50 rounded-full animate-pulse-soft"
                          style={{ animationDelay: "0.4s" }}
                        />
                      </div>
                      <p className="text-xs text-muted-foreground">
                        Documentos grandes podem levar alguns minutos...
                      </p>
                    </div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </ScrollArea>

          <div className="border-t border-border bg-card p-4">
            <div className="container max-w-3xl mx-auto">
              <div className="flex gap-3 items-end">
                <div className="flex-1 relative">
                  <Input
                    placeholder="Digite sua pergunta..."
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    onKeyPress={handleKeyPress}
                    className="h-11 pr-12 bg-background border-input focus:border-primary"
                  />
                </div>
                <Button
                  size="icon"
                  className="flex-shrink-0 h-11 w-11 bg-primary hover:bg-primary/90"
                  onClick={handleSendMessage}
                  disabled={!inputValue.trim() || isBusy}
                >
                  <Send className="h-5 w-5" />
                </Button>
              </div>
              <p className="text-xs text-muted-foreground text-center mt-3">
                O LumIA usa Groq e FAISS para responder baseado nos materiais de{" "}
                {displaySubjectName}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Chat;
