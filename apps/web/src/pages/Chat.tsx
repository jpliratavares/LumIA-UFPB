import { useState, useRef, useEffect, useCallback, useMemo } from "react";
import { Link, useParams, useNavigate, useSearchParams } from "react-router-dom";
import { getAuthHeaders } from "@/lib/api";
import { formatFileName, formatSubjectName, toSubjectApiKey } from "@/lib/format";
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
} from "lucide-react";

interface Message {
  id: number;
  type: "user" | "ai";
  content: string;
  timestamp: Date;
  sources?: string[];
  model?: string; // Qual modelo de IA gerou a resposta
  dokLevel?: number;
  dokConfidence?: number;
  theme?: string;
  traceId?: string;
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

interface ChatResponse {
  chat_id: string;
  subject: string;
}

interface ChatDetailResponse {
  chat_id: string;
  subject: string;
  messages: Array<{
    role: string;
    content: string;
  }>;
}

interface ChatSummary {
  chat_id: string;
  subject: string;
  message_count: number;
  preview: string;
  updated_at: number;
}

interface MessageResponse {
  answer: string;
  hits: Array<{
    text: string;
    source: string;
    score: number;
  }>;
  log?: string;
  model?: string; // Qual modelo de IA gerou a resposta
  dok_level?: number;
  dok_confidence?: number;
  theme?: string;
  trace_id?: string;
}

const buildWelcomeMessage = (displaySubjectName: string): Message => ({
  id: 1,
  type: "ai",
  content: `Olá! Sou o LumIA, assistente de **${displaySubjectName}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
  timestamp: new Date(),
});

const Chat = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const existingChatId = searchParams.get("chatId");
  const subjectName = useMemo(() => decodeURIComponent(id || "Matéria Desconhecida"), [id]);
  const displaySubjectName = useMemo(() => formatSubjectName(subjectName), [subjectName]);
  const subjectApiKey = useMemo(() => toSubjectApiKey(subjectName), [subjectName]);
  const [userName, setUserName] = useState<string>("Usuário");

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
          console.error("User ID não encontrado");
          setIsLoadingMateriais(false);
          return;
        }

        // Buscar materiais upados (shared + usuário) - não disponíveis no SIGAA
        const filesResponse = await fetch(
          `/subjects/${encodeURIComponent(subjectApiKey)}/files`,
          { headers: getAuthHeaders() }
        );

        if (!filesResponse.ok) {
          console.error("Erro ao buscar materiais:", filesResponse.status);
          setMateriais([]);
          setIsLoadingMateriais(false);
          return;
        }

        const data = await filesResponse.json();
        const files: UploadedFile[] = data.files || [];

        const materiaisConvertidos: Material[] = files.map((file, index) => ({
          id: index + 1,
          nome: file.nome || file.name || "Arquivo",
          tipo: (file.tipo || file.file_type || "PDF").toUpperCase(),
        }));

        setMateriais(materiaisConvertidos);
      } catch (error) {
        console.error("Erro ao carregar materiais:", error);
        setMateriais([]);
      } finally {
        setIsLoadingMateriais(false);
      }
    };

    loadMateriais();
  }, [subjectApiKey]);

  const [messages, setMessages] = useState<Message[]>(() =>
    [buildWelcomeMessage(displaySubjectName)]
  );
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [materiais, setMateriais] = useState<Material[]>([]);
  const [isLoadingMateriais, setIsLoadingMateriais] = useState(true);
  const [chatId, setChatId] = useState<string | null>(null);
  const [isInitializingChat, setIsInitializingChat] = useState(false);
  const [subjectChats, setSubjectChats] = useState<ChatSummary[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const loadSubjectChats = useCallback(async () => {
    try {
      const response = await fetch(
        `/chats?subject=${encodeURIComponent(subjectName)}`,
        { headers: getAuthHeaders(false) }
      );
      if (!response.ok) {
        setSubjectChats([]);
        return;
      }

      const chats = await response.json();
      setSubjectChats(Array.isArray(chats) ? chats : []);
    } catch (error) {
      console.error("Erro ao carregar historico da materia:", error);
      setSubjectChats([]);
    }
  }, [subjectName]);

  useEffect(() => {
    loadSubjectChats();
  }, [loadSubjectChats]);

  const initializeChat = useCallback(async () => {
    try {
      setIsInitializingChat(true);
      const userId = sessionStorage.getItem("user_id");
      if (!userId) {
        console.error("User ID não encontrado");
        return;
      }

      if (existingChatId) {
        const response = await fetch(`/chat/${encodeURIComponent(existingChatId)}`, {
          headers: getAuthHeaders(),
        });

        if (!response.ok) {
          throw new Error(`Erro ao carregar histórico: ${response.status}`);
        }

        const chatData: ChatDetailResponse = await response.json();
        setChatId(chatData.chat_id);
        const loadedMessages: Message[] = chatData.messages.map((message, index) => ({
          id: index + 1,
          type: message.role === "assistant" ? "ai" : "user",
          content: message.content,
          timestamp: new Date(),
        }));
        setMessages(
          loadedMessages.length > 0
            ? loadedMessages
            : [buildWelcomeMessage(displaySubjectName)]
        );
        return;
      }

      setChatId(null);
      setMessages([buildWelcomeMessage(displaySubjectName)]);
    } catch (error) {
      console.error("Erro ao inicializar chat:", error);
    } finally {
      setIsInitializingChat(false);
    }
  }, [displaySubjectName, existingChatId]);

  useEffect(() => {
    initializeChat();
  }, [initializeChat]);

  const handleSendMessage = async () => {
    if (!inputValue.trim() || isTyping || isInitializingChat) return;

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
      const userId = sessionStorage.getItem("user_id");
      if (!userId) {
        throw new Error("User ID não encontrado");
      }

      let activeChatId = chatId;
      if (!activeChatId) {
        setIsInitializingChat(true);
        const createResponse = await fetch('/chat', {
          method: 'POST',
          headers: getAuthHeaders(),
          body: JSON.stringify({
            subject: subjectName
          })
        });

        if (!createResponse.ok) {
          throw new Error(`Erro ao criar chat: ${createResponse.status}`);
        }

        const chatData: ChatResponse = await createResponse.json();
        activeChatId = chatData.chat_id;
        setChatId(chatData.chat_id);
      }

      const response = await fetch(`/chat/${activeChatId}/message`, {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({
          message: currentInput
        })
      });

      if (!response.ok) {
        throw new Error(`Erro na resposta da IA: ${response.status}`);
      }

      const messageData: MessageResponse = await response.json();

      // Extrair fontes dos hits
      const sources = messageData.hits?.map(hit => hit.source) || [];

      const aiMessage: Message = {
        id: messages.length + 2,
        type: "ai",
        content: messageData.answer,
        timestamp: new Date(),
        sources: sources.length > 0 ? [...new Set(sources)] : undefined, // Remove duplicatas
        model: messageData.model, // Armazenar qual modelo foi usado
        dokLevel: messageData.dok_level,
        dokConfidence: messageData.dok_confidence,
        theme: messageData.theme,
        traceId: messageData.trace_id,
      };

      setMessages((prev) => [...prev, aiMessage]);
      await loadSubjectChats();

    } catch (error) {
      console.error("Erro ao enviar mensagem:", error);

      const errorMessage: Message = {
        id: messages.length + 2,
        type: "ai",
        content: "Desculpe, ocorreu um erro ao processar sua mensagem. Tente novamente.",
        timestamp: new Date(),
      };

      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsTyping(false);
      setIsInitializingChat(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Header */}
      <header className="bg-primary py-3 px-4 shadow-md sticky top-0 z-50">
        <div className="container mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/dashboard")}
              aria-label="Voltar para o dashboard"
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
              <p className="text-primary-foreground/70 text-xs">
                LumIA
              </p>
            </div>
          </div>
          <Badge
            variant="secondary"
            className="bg-primary-foreground/20 text-primary-foreground border-0"
          >
            {isInitializingChat ? (
              <>
                <div className="w-3 h-3 border border-white border-t-transparent rounded-full animate-spin mr-1" />
                Inicializando...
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

      <div className="flex-1 flex">
        {/* Sidebar de Materiais */}
        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col overflow-hidden">
          {subjectChats.length > 0 && (
            <div className="min-h-0 flex-1 overflow-y-auto p-4 border-b border-border">
              <h3 className="font-display font-semibold text-foreground">
                Histórico desta matéria
              </h3>
              <div className="mt-3 space-y-2">
                {subjectChats.map((chat) => (
                  <Link
                    key={chat.chat_id}
                    to={`/chat/${encodeURIComponent(chat.subject)}?chatId=${encodeURIComponent(chat.chat_id)}`}
                    className={`block rounded-md border p-3 transition-colors ${
                      chat.chat_id === existingChatId
                        ? "border-primary bg-primary/10"
                        : "border-border hover:bg-muted/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium text-foreground line-clamp-2">
                        {chat.preview || "Conversa anterior"}
                      </p>
                      <Badge variant="outline" className="shrink-0">
                        {chat.message_count}
                      </Badge>
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          )}
          <div className="p-4 border-b border-border">
            <h3 className="font-display font-semibold text-foreground">
              Materiais
            </h3>
          </div>

          <ScrollArea className="flex-1 p-4">
            <div className="container max-w-3xl mx-auto space-y-2">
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
                  <p className="text-sm text-muted-foreground/70 mt-2">
                    Os materiais enviados pelo professor ou admin aparecerão aqui.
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
                        <p className="text-xs text-muted-foreground">
                          {material.tipo}
                        </p>
                      </div>
                    </div>
                  </Card>
                ))
              )}
            </div>
          </ScrollArea>
        </aside>

        {/* Área do Chat */}
        <div className="flex-1 flex flex-col">
          {subjectChats.length > 0 && (
            <div className="lg:hidden border-b border-border bg-card p-3">
              <p className="text-sm font-semibold text-foreground mb-2">
                Histórico desta matéria
              </p>
              <div className="flex gap-2 overflow-x-auto pb-1">
                {subjectChats.map((chat) => (
                  <Link
                    key={chat.chat_id}
                    to={`/chat/${encodeURIComponent(chat.subject)}?chatId=${encodeURIComponent(chat.chat_id)}`}
                    className={`min-w-56 rounded-md border p-3 transition-colors ${
                      chat.chat_id === existingChatId
                        ? "border-primary bg-primary/10"
                        : "border-border hover:bg-muted/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium text-foreground line-clamp-2">
                        {chat.preview || "Conversa anterior"}
                      </p>
                      <Badge variant="outline" className="shrink-0">
                        {chat.message_count}
                      </Badge>
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          )}
          {/* Mensagens */}
          <ScrollArea className="flex-1 p-4">
            <div className="container max-w-3xl mx-auto space-y-4">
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
                    className={`max-w-[min(42rem,85%)] break-words rounded-2xl px-4 py-3 ${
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
                    {message.type === "ai" && message.sources && message.sources.length > 0 && (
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
                    {message.type === "ai" && (message.dokLevel || message.theme || message.traceId) && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {message.dokLevel && (
                          <Badge variant="secondary" className="text-xs">
                            DOK {message.dokLevel}
                            {typeof message.dokConfidence === "number"
                              ? ` (${Math.round(message.dokConfidence * 100)}%)`
                              : ""}
                          </Badge>
                        )}
                        {message.theme && (
                          <Badge variant="outline" className="text-xs">
                            {message.theme}
                          </Badge>
                        )}
                        {message.traceId && (
                          <Badge variant="outline" className="text-xs font-mono">
                            {message.traceId.slice(0, 8)}
                          </Badge>
                        )}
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
                    <p className="text-xs text-muted-foreground">Documentos grandes podem levar alguns minutos...</p>
                    </div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          </ScrollArea>

          {/* Input de Mensagem */}
          <div className="border-t border-border bg-card p-4">
            <div className="container max-w-3xl mx-auto">
              <div className="flex gap-3 items-end">
                <div className="flex-1 relative">
                  <Input
                    placeholder="Digite sua pergunta..."
                    value={inputValue}
                    onChange={(e) => setInputValue(e.target.value)}
                    onKeyDown={handleKeyPress}
                    className="h-11 pr-12 bg-background border-input focus:border-primary"
                  />
                </div>
                <Button
                  size="icon"
                  className="flex-shrink-0 h-11 w-11 bg-primary hover:bg-primary/90"
                  onClick={handleSendMessage}
                  disabled={!inputValue.trim() || isTyping || isInitializingChat}
                  aria-label="Enviar mensagem"
                >
                  <Send className="h-5 w-5" />
                </Button>
              </div>
              <p className="text-xs text-muted-foreground text-center mt-3">
                O LumIA responde com base nos materiais disponíveis para {displaySubjectName}. Confira as fontes quando aparecerem.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Chat;
