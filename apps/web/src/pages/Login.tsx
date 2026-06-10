import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { GraduationCap, Lock, User, BookOpen, AlertCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { fetchUserPermissions } from "@/lib/api";

const Login = () => {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [portalType, setPortalType] = useState<"student" | "teacher">("student");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const response = await fetch("/sigaa/login", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          user_id: username,
          username: username,
          password: password,
          portal_type: portalType,
        }),
      });

      if (response.ok) {
        const data = await response.json();
        sessionStorage.setItem("user_id", data.user_id || username);
        sessionStorage.setItem("user_name", data.user_name || "Usuário");
        sessionStorage.setItem("user_role", data.role || "student");
        sessionStorage.setItem("subjects", JSON.stringify(data.subjects || []));
        if (data.token) {
          sessionStorage.setItem("token", data.token);
        }
        await fetchUserPermissions();
        navigate("/dashboard");
      } else {
        const errorData = await response.json();
        setError(errorData.detail || "Erro ao fazer login");
      }
    } catch (err) {
      setError("Erro de conexão com o servidor");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* Header Institucional */}
      <header className="bg-primary py-4 px-6 shadow-md">
        <div className="container mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="bg-primary-foreground/10 p-2 rounded-lg">
              <GraduationCap className="h-8 w-8 text-primary-foreground" />
            </div>
            <div>
              <h1 className="font-display text-xl font-bold text-primary-foreground">
                SIGAA
              </h1>
              <p className="text-primary-foreground/80 text-xs">
                Sistema Integrado de Gestão de Atividades Acadêmicas
              </p>
            </div>
          </div>
          <div className="hidden md:flex items-center gap-2 text-primary-foreground/90 text-sm">
            <BookOpen className="h-4 w-4" />
            <span>Universidade Federal da Paraíba</span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-md animate-fade-in">
          <Card className="shadow-card border-0">
            <CardHeader className="text-center pb-2">
              <div className="mx-auto bg-ufpb-light-blue p-4 rounded-full w-fit mb-4">
                <GraduationCap className="h-12 w-12 text-primary" />
              </div>
              <h2 className="font-display text-2xl font-bold text-foreground">
                Bem-vindo ao SIGAA
              </h2>
              <p className="text-muted-foreground text-sm mt-1">
                Acesse sua conta para continuar
              </p>
            </CardHeader>
            <CardContent className="pt-4">
              <form onSubmit={handleLogin} className="space-y-5">
                <div className="space-y-2">
                  <Label htmlFor="username" className="text-foreground font-medium">
                    Nome de Usuário
                  </Label>
                  <div className="relative">
                    <User className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="username"
                      type="text"
                      placeholder="Digite seu nome de usuário"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      className="pl-10 h-12 bg-background border-input focus:border-primary focus:ring-primary"
                      required
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="password" className="text-foreground font-medium">
                    Senha
                  </Label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <Input
                      id="password"
                      type="password"
                      placeholder="Digite sua senha"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="pl-10 h-12 bg-background border-input focus:border-primary focus:ring-primary"
                      required
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label className="text-foreground font-medium">Acesso no SIGAA</Label>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      type="button"
                      variant={portalType === "student" ? "default" : "outline"}
                      className="h-11"
                      onClick={() => setPortalType("student")}
                    >
                      Discente
                    </Button>
                    <Button
                      type="button"
                      variant={portalType === "teacher" ? "default" : "outline"}
                      className="h-11"
                      onClick={() => setPortalType("teacher")}
                    >
                      Docente
                    </Button>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Escolha o portal correspondente ao seu vínculo no SIGAA.
                  </p>
                </div>

                {error && (
                  <Alert variant="destructive">
                    <AlertCircle className="h-4 w-4" />
                    <AlertDescription>{error}</AlertDescription>
                  </Alert>
                )}

                <Button
                  type="submit"
                  disabled={loading}
                  className="w-full h-12 bg-primary hover:bg-primary/90 text-primary-foreground font-semibold text-base shadow-md hover:shadow-lg transition-all"
                >
                  {loading ? "Entrando..." : "Entrar"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <p className="text-center text-sm text-muted-foreground mt-6">
            © 2026 UFPB - Todos os direitos reservados
          </p>
        </div>
      </main>
    </div>
  );
};

export default Login;
