import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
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
  Clock,
  Users,
  LogOut,
  Settings,
} from "lucide-react";

const Dashboard = () => {
  const navigate = useNavigate();
  const [materias, setMaterias] = useState<string[]>([]);
  const [userName, setUserName] = useState<string>("Usuário");

  useEffect(() => {
    const storedSubjects = localStorage.getItem("subjects");
    if (storedSubjects) {
      setMaterias(JSON.parse(storedSubjects));
    }
    
    const storedUserName = localStorage.getItem("user_name");
    if (storedUserName) {
      setUserName(storedUserName);
    }
  }, []);

  const handleMateriaClick = (subject: string) => {
    navigate(`/chat/${encodeURIComponent(subject)}`);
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
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/admin")}
            >
              <Settings className="h-5 w-5" />
            </Button>
            <div className="hidden md:flex items-center gap-2 text-primary-foreground">
              <div className="bg-primary-foreground/20 p-1.5 rounded-full">
                <User className="h-4 w-4" />
              </div>
              <span className="text-sm font-medium">{userName}</span>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/")}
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
                    Escolha uma disciplina para conversar com o assistente de estudos por IA
                  </p>
                </div>

                {/* Grid de Matérias */}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {materias.map((subject, index) => (
                    <Card
                      key={index}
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
                          <CardTitle className="text-lg font-display mt-1 group-hover:text-primary transition-colors">
                            {subject}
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
