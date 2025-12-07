import { useState, useRef, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  GraduationCap,
  ArrowLeft,
  Send,
  Paperclip,
  FileText,
  Bot,
  User,
  Upload,
  X,
  Sparkles,
} from "lucide-react";

interface Message {
  id: number;
  type: "user" | "ai";
  content: string;
  timestamp: Date;
  sources?: string[]; // Fontes dos materiais usados
}

interface Material {
  id: number;
  nome: string;
  tipo: string;
}

interface ChatResponse {
  chat_id: string;
  subject: string;
}

interface MessageResponse {
  answer: string;
  hits: Array<{
    text: string;
    source: string;
    score: number;
  }>;
  log?: string;
}

const Chat = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const subjectName = decodeURIComponent(id || "Matéria Desconhecida");
  const [userName, setUserName] = useState<string>("Usuário");

  useEffect(() => {
    const storedUserName = localStorage.getItem("user_name");
    if (storedUserName) {
      setUserName(storedUserName);
    }
  }, []);

  useEffect(() => {
    const loadMateriais = async () => {
      try {
        setIsLoadingMateriais(true);

        // Primeiro, buscar todos os cursos para encontrar o course_id
        const userId = localStorage.getItem("user_id");
        if (!userId) {
          console.error("User ID não encontrado");
          setIsLoadingMateriais(false);
          return;
        }

        const coursesResponse = await fetch(`/api/sigaa/courses`, {
          headers: {
            'X-User-ID': userId
          }
        });

        if (!coursesResponse.ok) {
          console.error("Erro ao buscar cursos:", coursesResponse.status);
          setIsLoadingMateriais(false);
          return;
        }

        const coursesData = await coursesResponse.json();
        const courses = coursesData.courses || [];

        // Encontrar o curso que corresponde ao nome da matéria
        const currentCourse = courses.find((course: any) =>
          course.course_name?.toLowerCase().includes(subjectName.toLowerCase()) ||
          subjectName.toLowerCase().includes(course.course_name?.toLowerCase())
        );

        if (!currentCourse) {
          console.log("Curso não encontrado para:", subjectName);
          setIsLoadingMateriais(false);
          return;
        }

        setCourseId(currentCourse.course_id);

        // Agora buscar os arquivos do curso específico
        const filesResponse = await fetch(`/api/sigaa/courses/${currentCourse.course_id}/files`, {
          headers: {
            'X-User-ID': userId
          }
        });

        if (!filesResponse.ok) {
          console.error("Erro ao buscar arquivos:", filesResponse.status);
          setIsLoadingMateriais(false);
          return;
        }

        const courseFiles = await filesResponse.json();

        // Converter para o formato Material
        const materiaisConvertidos: Material[] = courseFiles.files.map((file: any, index: number) => ({
          id: index + 1,
          nome: file.name,
          tipo: file.file_type.toUpperCase() || "Arquivo"
        }));

        setMateriais(materiaisConvertidos);
      } catch (error) {
        console.error("Erro ao carregar materiais:", error);
      } finally {
        setIsLoadingMateriais(false);
      }
    };

    loadMateriais();
  }, [subjectName]);

  const [messages, setMessages] = useState<Message[]>([
    {
      id: 1,
      type: "ai",
      content: `Olá! 👋 Sou o assistente de estudos de **${subjectName}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
      timestamp: new Date(),
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [materiais, setMateriais] = useState<Material[]>([]);
  const [courseId, setCourseId] = useState<string>("");
  const [isLoadingMateriais, setIsLoadingMateriais] = useState(true);
  const [showUpload, setShowUpload] = useState(false);
  const [chatId, setChatId] = useState<string | null>(null);
  const [isInitializingChat, setIsInitializingChat] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const initializeChat = async () => {
    try {
      setIsInitializingChat(true);
      const userId = localStorage.getItem("user_id");
      if (!userId) {
        console.error("User ID não encontrado");
        return;
      }

      const response = await fetch('/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-User-ID': userId
        },
        body: JSON.stringify({
          subject: subjectName
        })
      });

      if (!response.ok) {
        throw new Error(`Erro ao criar chat: ${response.status}`);
      }

      const chatData: ChatResponse = await response.json();
      setChatId(chatData.chat_id);
      console.log("Chat inicializado:", chatData.chat_id);
    } catch (error) {
      console.error("Erro ao inicializar chat:", error);
    } finally {
      setIsInitializingChat(false);
    }
  };

  useEffect(() => {
    initializeChat();
  }, [subjectName]);

  const handleSendMessage = async () => {
    if (!inputValue.trim() || !chatId) return;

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
      const userId = localStorage.getItem("user_id");
      if (!userId) {
        throw new Error("User ID não encontrado");
      }

      const response = await fetch(`/chat/${chatId}/message`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-User-ID': userId
        },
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
        sources: sources.length > 0 ? [...new Set(sources)] : undefined // Remove duplicatas
      };

      setMessages((prev) => [...prev, aiMessage]);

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
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const handleUpload = () => {
    // Simula upload
    const novoMaterial: Material = {
      id: materiais.length + 1,
      nome: `Documento ${materiais.length + 1}.pdf`,
      tipo: "PDF",
    };
    setMateriais((prev) => [...prev, novoMaterial]);
    setShowUpload(false);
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
            >
              <ArrowLeft className="h-5 w-5" />
            </Button>
            <div className="bg-blue-500 p-2 rounded-lg">
              <GraduationCap className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="font-display text-base font-bold text-primary-foreground">
                {subjectName}
              </h1>
              <p className="text-primary-foreground/70 text-xs">
                Assistente IA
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
        <aside className="hidden lg:flex w-72 border-r border-border bg-card flex-col">
          <div className="p-4 border-b border-border">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-display font-semibold text-foreground">
                Materiais
              </h3>
              <Button
                variant="outline"
                size="sm"
                className="h-8 text-xs"
                onClick={() => setShowUpload(!showUpload)}
              >
                <Upload className="h-3 w-3 mr-1" />
                Upload
              </Button>
            </div>

            {showUpload && (
              <Card className="p-4 mb-3 border-dashed border-2 border-primary/30 bg-ufpb-light-blue animate-fade-in">
                <div className="text-center">
                  <Paperclip className="h-8 w-8 mx-auto text-primary mb-2" />
                  <p className="text-sm text-muted-foreground mb-3">
                    Arraste arquivos ou clique para enviar
                  </p>
                  <Button size="sm" onClick={handleUpload}>
                    Selecionar Arquivo
                  </Button>
                </div>
              </Card>
            )}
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
                    Os materiais aparecerão aqui após a sincronização com o SIGAA.
                  </p>
                </div>
              ) : (
                materiais.map((material) => (
                  <Card
                    key={material.id}
                    className="p-3 hover:bg-muted/50 cursor-pointer transition-colors group"
                  >
                    <div className="flex items-start gap-3">
                      <div className="bg-destructive/10 p-2 rounded">
                        <FileText className="h-4 w-4 text-destructive" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-foreground truncate">
                          {material.nome}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {material.tipo}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-6 w-6 opacity-0 group-hover:opacity-100 transition-opacity"
                      >
                        <X className="h-3 w-3" />
                      </Button>
                    </div>
                  </Card>
                ))
              )}
            </div>
          </ScrollArea>
        </aside>

        {/* Área do Chat */}
        <div className="flex-1 flex flex-col">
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
                    className={`max-w-[80%] rounded-2xl px-4 py-3 ${
                      message.type === "user"
                        ? "bg-primary text-primary-foreground rounded-tr-md"
                        : "bg-card border border-border rounded-tl-md shadow-sm"
                    }`}
                  >
                    <p className="text-sm whitespace-pre-wrap leading-relaxed">
                      {message.content}
                    </p>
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
                              {source}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                    <p
                      className={`text-xs mt-2 ${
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
                  </div>
                </div>
              ))}

              {isTyping && (
                <div className="flex gap-3 animate-fade-in">
                  <div className="flex-shrink-0 w-8 h-8 rounded-full bg-ufpb-light-blue flex items-center justify-center">
                    <Bot className="h-4 w-4 text-primary" />
                  </div>
                  <div className="bg-card border border-border rounded-2xl rounded-tl-md px-4 py-3 shadow-sm">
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
                <Button
                  variant="outline"
                  size="icon"
                  className="flex-shrink-0 h-11 w-11 lg:hidden"
                  onClick={() => setShowUpload(!showUpload)}
                >
                  <Paperclip className="h-5 w-5" />
                </Button>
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
                  disabled={!inputValue.trim() || isTyping || !chatId || isInitializingChat}
                >
                  <Send className="h-5 w-5" />
                </Button>
              </div>
              <p className="text-xs text-muted-foreground text-center mt-3">
                O assistente IA usa Groq e FAISS para responder baseado nos materiais de {subjectName}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Chat;
