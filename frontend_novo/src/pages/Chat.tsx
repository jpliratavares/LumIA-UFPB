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

const materiasData: Record<number, { nome: string; codigo: string; cor: string }> = {
  1: { nome: "Programação I", codigo: "1411167", cor: "bg-blue-500" },
  2: { nome: "Cálculo II", codigo: "1411168", cor: "bg-emerald-500" },
  3: { nome: "Física I", codigo: "1411169", cor: "bg-purple-500" },
  4: { nome: "Álgebra Linear", codigo: "1411170", cor: "bg-orange-500" },
  5: { nome: "Introdução à Computação", codigo: "1411171", cor: "bg-pink-500" },
  6: { nome: "Estatística", codigo: "1411172", cor: "bg-cyan-500" },
};

interface Message {
  id: number;
  type: "user" | "ai";
  content: string;
  timestamp: Date;
}

interface Material {
  id: number;
  nome: string;
  tipo: string;
}

const Chat = () => {
  const { id } = useParams();
  const navigate = useNavigate();
  const materiaId = parseInt(id || "1");
  const materia = materiasData[materiaId] || materiasData[1];

  const [messages, setMessages] = useState<Message[]>([
    {
      id: 1,
      type: "ai",
      content: `Olá! 👋 Sou o assistente de estudos de **${materia.nome}**. Posso te ajudar a entender os conceitos da disciplina, resolver exercícios e tirar dúvidas sobre os materiais enviados.\n\nComo posso te ajudar hoje?`,
      timestamp: new Date(),
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [materiais, setMateriais] = useState<Material[]>([
    { id: 1, nome: "Apostila - Capítulo 1.pdf", tipo: "PDF" },
    { id: 2, nome: "Slides Aula 01.pdf", tipo: "PDF" },
  ]);
  const [showUpload, setShowUpload] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSendMessage = () => {
    if (!inputValue.trim()) return;

    const userMessage: Message = {
      id: messages.length + 1,
      type: "user",
      content: inputValue,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");
    setIsTyping(true);

    // Simula resposta da IA
    setTimeout(() => {
      const aiResponses = [
        "Ótima pergunta! Deixa eu te explicar isso de forma simples...\n\nO conceito que você mencionou é fundamental para entender os próximos tópicos. Basicamente, funciona assim: quando aplicamos essa teoria na prática, conseguimos resolver problemas mais complexos de forma estruturada.",
        "Entendi sua dúvida! Com base nos materiais que você enviou, posso ver que esse assunto é abordado no capítulo 3.\n\nA ideia principal é que...",
        "Vou te ajudar com isso! 📚\n\nPrimeiro, vamos revisar o conceito básico e depois passamos para aplicações práticas. Você quer que eu sugira alguns exercícios também?",
      ];

      const aiMessage: Message = {
        id: messages.length + 2,
        type: "ai",
        content: aiResponses[Math.floor(Math.random() * aiResponses.length)],
        timestamp: new Date(),
      };

      setMessages((prev) => [...prev, aiMessage]);
      setIsTyping(false);
    }, 1500);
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
            <div className={`${materia.cor} p-2 rounded-lg`}>
              <GraduationCap className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="font-display text-base font-bold text-primary-foreground">
                {materia.nome}
              </h1>
              <p className="text-primary-foreground/70 text-xs">
                {materia.codigo} • Assistente IA
              </p>
            </div>
          </div>
          <Badge
            variant="secondary"
            className="bg-primary-foreground/20 text-primary-foreground border-0"
          >
            <Sparkles className="h-3 w-3 mr-1" />
            IA Ativa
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
            <div className="space-y-2">
              {materiais.map((material) => (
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
              ))}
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
                  disabled={!inputValue.trim() || isTyping}
                >
                  <Send className="h-5 w-5" />
                </Button>
              </div>
              <p className="text-xs text-muted-foreground text-center mt-3">
                O assistente IA usa os materiais enviados para responder suas
                dúvidas
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Chat;
