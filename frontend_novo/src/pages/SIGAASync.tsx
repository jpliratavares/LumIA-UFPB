import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { Download, RefreshCw, FileText, AlertCircle } from "lucide-react";

interface SyncStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  progress: number;
  current_course: string;
  total_courses: number;
  processed_courses: number;
  found_files: number;
  message: string;
  error: string;
}

interface CourseFiles {
  course_id: string;
  course_name: string;
  files: Array<{
    name: string;
    url: string;
    file_type: string;
  }>;
  last_sync: number;
}

const SIGAASync = () => {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [courses, setCourses] = useState<CourseFiles[]>([]);
  const [credentials, setCredentials] = useState({
    username: '',
    password: ''
  });
  const [isStarting, setIsStarting] = useState(false);
  const { toast } = useToast();

  // Poll status every 2 seconds when running
  useEffect(() => {
    let interval: NodeJS.Timeout;

    if (status?.status === 'running') {
      interval = setInterval(fetchStatus, 2000);
    }

    return () => {
      if (interval) clearInterval(interval);
    };
  }, [status?.status]);

  const fetchStatus = async () => {
    try {
      const token = sessionStorage.getItem("token");
      const userId = sessionStorage.getItem("user_id");
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      else if (userId) headers["X-User-Id"] = userId;

      const response = await fetch('/api/sigaa/sync/status', { headers });
      if (response.ok) {
        const data = await response.json();
        setStatus(data);
      }
    } catch (error) {
      console.error('Failed to fetch sync status:', error);
    }
  };

  const fetchCourses = async () => {
    try {
      const token = sessionStorage.getItem("token");
      const userId = sessionStorage.getItem("user_id");
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      else if (userId) headers["X-User-Id"] = userId;

      const response = await fetch('/api/sigaa/courses', { headers });
      if (response.ok) {
        const data = await response.json();
        setCourses(data.courses);
      }
    } catch (error) {
      console.error('Failed to fetch courses:', error);
    }
  };

  const startSync = async () => {
    if (!credentials.username || !credentials.password) {
      toast({
        title: "Credenciais necessárias",
        description: "Por favor, preencha usuário e senha do SIGAA.",
        variant: "destructive"
      });
      return;
    }

    setIsStarting(true);
    try {
      const userId = sessionStorage.getItem("user_id") || credentials.username;
      const token = sessionStorage.getItem("token");
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = `Bearer ${token}`;
      else if (userId) headers["X-User-Id"] = userId;

      const response = await fetch('/api/sigaa/sync/start', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          user_id: userId,
          username: credentials.username,
          password: credentials.password
        })
      });

      if (response.ok) {
        const result = await response.json();
        if (result.status === 'started') {
          toast({
            title: "Sincronização iniciada",
            description: "A sincronização está rodando em background."
          });
          fetchStatus(); // Get initial status
        } else if (result.status === 'already_running') {
          toast({
            title: "Sincronização já em andamento",
            description: "Aguarde a conclusão da sincronização atual."
          });
        }
      } else {
        throw new Error('Failed to start sync');
      }
    } catch (error) {
      toast({
        title: "Erro ao iniciar sincronização",
        description: "Verifique suas credenciais e tente novamente.",
        variant: "destructive"
      });
    } finally {
      setIsStarting(false);
    }
  };

  const downloadFile = async (courseId: string, fileIndex: number) => {
    try {
      const token = sessionStorage.getItem("token");
      const userId = sessionStorage.getItem("user_id");
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      else if (userId) headers["X-User-Id"] = userId;

      const response = await fetch(`/api/sigaa/download/${courseId}/${fileIndex}`, {
        method: 'POST',
        headers
      });

      if (response.ok) {
        toast({
          title: "Download iniciado",
          description: "O download será implementado em breve."
        });
      }
    } catch (error) {
      toast({
        title: "Erro no download",
        description: "Não foi possível iniciar o download.",
        variant: "destructive"
      });
    }
  };

  useEffect(() => {
    fetchStatus();
    fetchCourses();
  }, []);

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'running': return 'bg-blue-500';
      case 'completed': return 'bg-green-500';
      case 'error': return 'bg-red-500';
      default: return 'bg-gray-500';
    }
  };

  const getFileIcon = (fileType: string) => {
    return <FileText className="h-4 w-4" />;
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold">Sincronização SIGAA</h1>
        <Button onClick={() => { fetchStatus(); fetchCourses(); }}>
          <RefreshCw className="h-4 w-4 mr-2" />
          Atualizar
        </Button>
      </div>

      {/* Status Card */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <div className={`w-3 h-3 rounded-full ${getStatusColor(status?.status || 'idle')}`} />
            Status da Sincronização
          </CardTitle>
          <CardDescription>
            {status?.message || 'Sistema pronto para sincronização'}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {status?.status === 'running' && (
            <div className="space-y-2">
              <Progress value={status.progress * 100} />
              <p className="text-sm text-muted-foreground">
                {status.processed_courses}/{status.total_courses} matérias processadas
                {status.current_course && ` - ${status.current_course}`}
              </p>
            </div>
          )}

          {status?.status === 'error' && (
            <div className="flex items-center gap-2 text-red-600">
              <AlertCircle className="h-4 w-4" />
              <span>{status.error}</span>
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-center">
            <div>
              <div className="text-2xl font-bold">{status?.total_courses || 0}</div>
              <div className="text-sm text-muted-foreground">Matérias</div>
            </div>
            <div>
              <div className="text-2xl font-bold">{status?.processed_courses || 0}</div>
              <div className="text-sm text-muted-foreground">Processadas</div>
            </div>
            <div>
              <div className="text-2xl font-bold">{status?.found_files || 0}</div>
              <div className="text-sm text-muted-foreground">Arquivos</div>
            </div>
            <div>
              <div className="text-2xl font-bold">{courses.length}</div>
              <div className="text-sm text-muted-foreground">Cursos OK</div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Credentials Card */}
      <Card>
        <CardHeader>
          <CardTitle>Credenciais SIGAA</CardTitle>
          <CardDescription>
            Digite suas credenciais para iniciar a sincronização
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label htmlFor="username">Usuário</Label>
              <Input
                id="username"
                type="text"
                value={credentials.username}
                onChange={(e) => setCredentials(prev => ({ ...prev, username: e.target.value }))}
                placeholder="Seu usuário SIGAA"
              />
            </div>
            <div>
              <Label htmlFor="password">Senha</Label>
              <Input
                id="password"
                type="password"
                value={credentials.password}
                onChange={(e) => setCredentials(prev => ({ ...prev, password: e.target.value }))}
                placeholder="Sua senha SIGAA"
              />
            </div>
          </div>
          <Button
            onClick={startSync}
            disabled={isStarting || status?.status === 'running'}
            className="w-full"
          >
            {isStarting ? 'Iniciando...' : 'Iniciar Sincronização'}
          </Button>
        </CardContent>
      </Card>

      {/* Courses List */}
      <div className="space-y-4">
        <h2 className="text-2xl font-bold">Cursos Sincronizados</h2>

        {courses.length === 0 ? (
          <Card>
            <CardContent className="py-8 text-center text-muted-foreground">
              Nenhum curso sincronizado ainda. Inicie uma sincronização para ver os arquivos disponíveis.
            </CardContent>
          </Card>
        ) : (
          courses.map((course) => (
            <Card key={course.course_id}>
              <CardHeader>
                <CardTitle className="flex items-center justify-between">
                  <span>{course.course_name}</span>
                  <Badge variant="secondary">
                    {course.files.length} arquivo{course.files.length !== 1 ? 's' : ''}
                  </Badge>
                </CardTitle>
                <CardDescription>
                  Última sincronização: {new Date(course.last_sync * 1000).toLocaleString()}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-2">
                  {course.files.map((file, index) => (
                    <div key={index} className="flex items-center justify-between p-2 border rounded">
                      <div className="flex items-center gap-2">
                        {getFileIcon(file.file_type)}
                        <span className="font-medium">{file.name}</span>
                        <Badge variant="outline">{file.file_type}</Badge>
                      </div>
                      <Button
                        size="sm"
                        onClick={() => downloadFile(course.course_id, index)}
                      >
                        <Download className="h-4 w-4 mr-1" />
                        Baixar
                      </Button>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
};

export default SIGAASync;