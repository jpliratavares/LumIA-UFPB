import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { getAuthHeaders, getStoredSubjects, fetchUserPermissions, UserPermissions } from "@/lib/api";
import { formatFileName, formatSubjectName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  GraduationCap,
  ArrowLeft,
  Upload,
  FileText,
  Trash2,
  Plus,
  Save,
  X,
  CheckCircle,
  AlertCircle,
  Lock,
  Users,
  LayoutDashboard,
} from "lucide-react";

interface Material {
  id?: string;
  nome?: string;
  name?: string;  // SIGAA usa "name"
  tipo?: string;
  file_type?: string;  // SIGAA usa "file_type"
  url?: string;
  course_id: string;
  course_name: string;
}

interface Course {
  course_id: string;
  course_name: string;
  files: Material[];
  source?: 'sigaa' | 'filesystem';
}

interface SigaaCourse {
  course_id: string;
  course_name: string;
  files?: Material[];
}

interface UserTokenLimit {
  user_id: string;
  daily_limit: number;
  usage_today: number;
  last_reset_date: string | null;
}

const Admin = () => {
  const navigate = useNavigate();
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<string>("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState<{ type: 'success' | 'error', text: string } | null>(null);

  // Estados para limites de tokens
  const [userLimits, setUserLimits] = useState<UserTokenLimit[]>([]);
  const [isLoadingLimits, setIsLoadingLimits] = useState(false);
  const [editingUserId, setEditingUserId] = useState<string | null>(null);
  const [newLimitValue, setNewLimitValue] = useState<number>(100);
  const [adminUser, setAdminUser] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [permissions, setPermissions] = useState<UserPermissions | null>(null);

  // Novo material sendo adicionado
  const [newMaterial, setNewMaterial] = useState({
    nome: "",
    tipo: "PDF",
    url: ""
  });

  const [uploadMode, setUploadMode] = useState<'file' | 'url'>('file');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Estado para nova matéria
  const [showNewSubjectForm, setShowNewSubjectForm] = useState(false);
  const [newSubjectName, setNewSubjectName] = useState("");

  useEffect(() => {
    const init = async () => {
      const perms = await fetchUserPermissions();
      if (!perms?.can_upload_content) {
        navigate("/dashboard");
        return;
      }
      setPermissions(perms);
      await loadCourses(perms);
    };
    init();
  }, [navigate]);

  const loadCourses = async (perms: UserPermissions | null = permissions) => {
    try {
      setIsLoading(true);
      const userId = sessionStorage.getItem("user_id");
      if (!userId) {
        setMessage({ type: 'error', text: 'User ID não encontrado' });
        return;
      }

      // Carregar cursos do SIGAA
      const coursesResponse = await fetch(`/api/sigaa/courses`, {
        headers: getAuthHeaders(),
      });

      let sigaaCourses: SigaaCourse[] = [];
      if (coursesResponse.ok) {
        const coursesData = await coursesResponse.json();
        sigaaCourses = coursesData.courses || [];
      }

      // Carregar matérias do usuário ou todas (admin da plataforma)
      let existingSubjects: Array<{ id: string; name: string; raw?: string | null }> = [];
      if (perms?.can_manage_platform) {
        const subjectsResponse = await fetch(`/admin/subjects`, {
          headers: getAuthHeaders(),
        });
        if (subjectsResponse.ok) {
          const subjectsData = await subjectsResponse.json();
          existingSubjects = (subjectsData.subjects || []).map((name: string) => ({
            id: name,
            name: name.replace(/_/g, " "),
          }));
        }
      } else {
        const subjectsResponse = await fetch(`/subjects`, {
          headers: getAuthHeaders(),
        });
        if (subjectsResponse.ok) {
          const subjectsData = await subjectsResponse.json();
          existingSubjects = subjectsData.subjects || [];
        }
      }

      // Combinar cursos do SIGAA com matérias existentes
      const combinedCourses = new Map<string, Course>();

      // Adicionar cursos do SIGAA
      sigaaCourses.forEach((course) => {
        combinedCourses.set(course.course_id, {
          course_id: course.course_id,
          course_name: course.course_name,
          files: course.files || [],
          source: 'sigaa'
        });
      });

      // Adicionar matérias existentes que não estão no SIGAA
      existingSubjects.forEach((subject) => {
        const courseId = subject.id;
        if (!combinedCourses.has(courseId)) {
          combinedCourses.set(courseId, {
            course_id: courseId,
            course_name: subject.name,
            files: [],
            source: 'filesystem'
          });
        }
      });

      const finalCourses = Array.from(combinedCourses.values());
      setCourses(finalCourses);

    } catch (error) {
      console.error("Erro ao carregar cursos:", error);
      setMessage({ type: 'error', text: 'Erro ao carregar cursos e matérias' });
    } finally {
      setIsLoading(false);
    }
  };

  const loadUserLimits = async () => {
    if (!adminUser || !adminPassword) {
      setMessage({ type: 'error', text: 'Credenciais de admin são obrigatórias' });
      return;
    }

    try {
      setIsLoadingLimits(true);
      const auth = btoa(`${adminUser}:${adminPassword}`);
      
      const response = await fetch('/api/admin/users/token-limits', {
        headers: {
          'Authorization': `Basic ${auth}`
        }
      });

      if (!response.ok) {
        if (response.status === 403) {
          throw new Error('Credenciais de admin inválidas');
        }
        throw new Error(`Erro ao carregar limites: ${response.status}`);
      }

      const data = await response.json();
      setUserLimits(data.users || []);
      setMessage({ type: 'success', text: 'Limites carregados com sucesso!' });
      setTimeout(() => setMessage(null), 3000);
    } catch (error) {
      console.error("Erro ao carregar limites:", error);
      setMessage({ type: 'error', text: error instanceof Error ? error.message : 'Erro ao carregar limites' });
    } finally {
      setIsLoadingLimits(false);
    }
  };

  const handleSetLimit = async (userId: string, newLimit: number) => {
    if (newLimit <= 0) {
      setMessage({ type: 'error', text: 'Limite deve ser maior que 0' });
      return;
    }

    if (!adminUser || !adminPassword) {
      setMessage({ type: 'error', text: 'Credenciais de admin são obrigatórias' });
      return;
    }

    try {
      const auth = btoa(`${adminUser}:${adminPassword}`);
      
      const response = await fetch(`/api/admin/users/${userId}/token-limit`, {
        method: 'POST',
        headers: {
          'Authorization': `Basic ${auth}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ daily_limit: newLimit })
      });

      if (!response.ok) {
        throw new Error(`Erro ao definir limite: ${response.status}`);
      }

      // Atualizar lista local
      setUserLimits(prev => prev.map(u => 
        u.user_id === userId ? { ...u, daily_limit: newLimit } : u
      ));
      
      setEditingUserId(null);
      setMessage({ type: 'success', text: `Limite de ${newLimit} perguntas/dia definido para ${userId}` });
      setTimeout(() => setMessage(null), 3000);
    } catch (error) {
      console.error("Erro ao definir limite:", error);
      setMessage({ type: 'error', text: error instanceof Error ? error.message : 'Erro ao definir limite' });
    }
  };

  const handleResetUsage = async (userId: string) => {
    if (!adminUser || !adminPassword) {
      setMessage({ type: 'error', text: 'Credenciais de admin são obrigatórias' });
      return;
    }

    try {
      const auth = btoa(`${adminUser}:${adminPassword}`);
      
      const response = await fetch(`/api/admin/users/${userId}/reset-usage`, {
        method: 'POST',
        headers: {
          'Authorization': `Basic ${auth}`
        }
      });

      if (!response.ok) {
        throw new Error(`Erro ao resetar uso: ${response.status}`);
      }

      // Atualizar lista local
      setUserLimits(prev => prev.map(u => 
        u.user_id === userId ? { ...u, usage_today: 0 } : u
      ));
      
      setMessage({ type: 'success', text: `Uso diário resetado para ${userId}` });
      setTimeout(() => setMessage(null), 3000);
    } catch (error) {
      console.error("Erro ao resetar uso:", error);
      setMessage({ type: 'error', text: error instanceof Error ? error.message : 'Erro ao resetar uso' });
    }
  };

  const handleCourseChange = async (courseId: string) => {
    setSelectedCourse(courseId);

    if (!courseId) return;

    const selectedCourseData = courses.find(c => c.course_id === courseId);
    if (!selectedCourseData) return;

    // Carregar arquivos do shared (uploads via Admin) para exibir junto
    const subjectForApi = (selectedCourseData.course_name || '').replace(/\s+/g, '_');
    if (!subjectForApi) return;

    try {
      const res = await fetch(`/admin/subjects/${encodeURIComponent(subjectForApi)}/files`, {
        headers: getAuthHeaders(),
      });
      if (res.ok) {
        const data = await res.json();
        const sharedFiles = data.files || [];
        setCourses(prev => prev.map(c => {
          if (c.course_id !== courseId) return c;
          if (c.source === 'filesystem') {
            return { ...c, files: sharedFiles };
          }
          // SIGAA: mesclar arquivos do shared com os do SIGAA (evitar duplicatas por nome)
          const sigaaNames = new Set((c.files || []).map((f: Material) => (f.nome || f.name) || ''));
          const extra = sharedFiles.filter((f: Material) => !sigaaNames.has(f.nome || f.name || ''));
          return { ...c, files: [...(c.files || []), ...extra] };
        }));
      }
    } catch (error) {
      console.error("Erro ao carregar arquivos da matéria:", error);
    }
  };

  const handleAddMaterial = async () => {
    if (!selectedCourse || !newMaterial.nome.trim()) {
      setMessage({ type: 'error', text: 'Selecione uma matéria e preencha o nome do material' });
      return;
    }

    try {
      setIsSaving(true);
      const userId = sessionStorage.getItem("user_id");

      // Simula upload do arquivo (em produção, isso seria feito via API)
      const materialData = {
        id: Date.now().toString(),
        nome: newMaterial.nome,
        tipo: newMaterial.tipo,
        url: newMaterial.url || `uploaded_${Date.now()}.${newMaterial.tipo.toLowerCase()}`,
        course_id: selectedCourse,
        course_name: courses.find(c => c.course_id === selectedCourse)?.course_name || ""
      };

      // Atualiza o estado local (em produção, isso viria do backend)
      setCourses(prev => prev.map(course =>
        course.course_id === selectedCourse
          ? { ...course, files: [...course.files, materialData] }
          : course
      ));

      // Limpa o formulário
      setNewMaterial({ nome: "", tipo: "PDF", url: "" });

      setMessage({ type: 'success', text: 'Material adicionado com sucesso!' });
      setTimeout(() => setMessage(null), 3000);

    } catch (error) {
      console.error("Erro ao adicionar material:", error);
      setMessage({ type: 'error', text: 'Erro ao adicionar material' });
    } finally {
      setIsSaving(false);
    }
  };

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) {
      setSelectedFile(null);
      return;
    }

    const allowedTypes = ['application/pdf', 'text/plain'];
    if (!allowedTypes.includes(file.type)) {
      setMessage({ type: 'error', text: 'Apenas arquivos PDF e TXT são permitidos' });
      event.target.value = '';
      setSelectedFile(null);
      return;
    }

    setSelectedFile(file);
    setMessage(null);
  };

  const handleFileUpload = async () => {
    if (!selectedFile || !selectedCourse) {
      setMessage({ type: 'error', text: 'Selecione um arquivo e uma matéria' });
      return;
    }

    try {
      setIsSaving(true);
      const selectedCourseData = courses.find(c => c.course_id === selectedCourse);

      const formData = new FormData();
      formData.append('file', selectedFile);
      formData.append('course_id', selectedCourse);
      formData.append('course_name', selectedCourseData?.course_name || '');

      const headers: Record<string, string> = {};
      const token = sessionStorage.getItem("token");
      const uid = sessionStorage.getItem("user_id");
      if (token) headers["Authorization"] = `Bearer ${token}`;
      else if (uid) headers["X-User-Id"] = uid;

      const response = await fetch('/admin/upload-file', {
        method: 'POST',
        headers,
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || `Erro no upload: ${response.status}`);
      }

      const result = await response.json();

      setCourses(prev => prev.map(course =>
        course.course_id === selectedCourse
          ? { ...course, files: [...course.files, result.file] }
          : course
      ));

      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }

      const msg = result.indexing_status === 'in_progress'
        ? 'Arquivo enviado com sucesso! Indexação em andamento...'
        : 'Arquivo enviado com sucesso!';
      setMessage({ type: 'success', text: msg });
      setTimeout(() => setMessage(null), 5000);

    } catch (error) {
      console.error("Erro no upload:", error);
      setMessage({ type: 'error', text: error instanceof Error ? error.message : 'Erro ao enviar arquivo' });
    } finally {
      setIsSaving(false);
    }
  };

  const handleUrlUpload = async () => {
    if (!selectedCourse || !newMaterial.url.trim()) {
      setMessage({ type: 'error', text: 'Selecione uma matéria e insira uma URL válida' });
      return;
    }

    // Validar URL
    try {
      new URL(newMaterial.url);
    } catch {
      setMessage({ type: 'error', text: 'URL inválida' });
      return;
    }

    try {
      setIsSaving(true);
      const userId = sessionStorage.getItem("user_id");
      const selectedCourseData = courses.find(c => c.course_id === selectedCourse);

      const response = await fetch('/admin/upload-url', {
        method: 'POST',
        headers: getAuthHeaders(),
        body: JSON.stringify({
          url: newMaterial.url,
          course_id: selectedCourse,
          course_name: selectedCourseData?.course_name || '',
          filename: newMaterial.nome.trim() || undefined
        })
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || `Erro no upload: ${response.status}`);
      }

      const result = await response.json();

      // Atualiza o estado local
      setCourses(prev => prev.map(course =>
        course.course_id === selectedCourse
          ? { ...course, files: [...course.files, result.file] }
          : course
      ));

      // Limpar formulário
      setNewMaterial({ nome: "", tipo: "PDF", url: "" });

      const msg = result.indexing_status === 'in_progress'
        ? 'Documentação baixada com sucesso! Indexação em andamento...'
        : 'Documentação baixada com sucesso!';
      setMessage({ type: 'success', text: msg });
      setTimeout(() => setMessage(null), 5000);

    } catch (error) {
      console.error("Erro no upload de URL:", error);
      setMessage({ type: 'error', text: error instanceof Error ? error.message : 'Erro ao baixar documentação' });
    } finally {
      setIsSaving(false);
    }
  };

  const handleCreateSubject = async () => {
    if (!newSubjectName.trim()) {
      setMessage({ type: 'error', text: 'Digite o nome da matéria' });
      return;
    }

    try {
      setIsSaving(true);
      const userId = sessionStorage.getItem("user_id");

      // Criar nova matéria no sistema de arquivos
      const courseId = `local_${newSubjectName.replace(/\s+/g, '_').toLowerCase()}`;

      // Verificar se já existe
      if (courses.some(c => c.course_name.toLowerCase() === newSubjectName.toLowerCase())) {
        setMessage({ type: 'error', text: 'Esta matéria já existe' });
        return;
      }

      const newCourse = {
        course_id: courseId,
        course_name: newSubjectName,
        files: [],
        source: 'filesystem' as const
      };

      // Adicionar ao estado local
      setCourses(prev => [...prev, newCourse]);
      setSelectedCourse(courseId);
      setNewSubjectName("");
      setShowNewSubjectForm(false);

      setMessage({ type: 'success', text: 'Matéria criada com sucesso!' });
      setTimeout(() => setMessage(null), 3000);

    } catch (error) {
      console.error("Erro ao criar matéria:", error);
      setMessage({ type: 'error', text: 'Erro ao criar matéria' });
    } finally {
      setIsSaving(false);
    }
  };

  const handleRemoveMaterial = async (courseId: string, materialId: string | undefined, materialName?: string) => {
    try {
      // Em produção, isso seria uma chamada para a API
      setCourses(prev => prev.map(course =>
        course.course_id === courseId
          ? { ...course, files: course.files.filter(f =>
              materialId ? f.id !== materialId : (f.nome || f.name) !== materialName
            ) }
          : course
      ));

      setMessage({ type: 'success', text: 'Material removido com sucesso!' });
      setTimeout(() => setMessage(null), 3000);

    } catch (error) {
      console.error("Erro ao remover material:", error);
      setMessage({ type: 'error', text: 'Erro ao remover material' });
    }
  };

  const selectedCourseData = courses.find(c => c.course_id === selectedCourse);

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="bg-primary py-3 px-6 shadow-md sticky top-0 z-50">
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
            <div className="bg-primary-foreground/10 p-2 rounded-lg">
              <GraduationCap className="h-6 w-6 text-primary-foreground" />
            </div>
            <div>
              <h1 className="font-display text-lg font-bold text-primary-foreground">
                Administração
              </h1>
              <p className="text-primary-foreground/70 text-xs">
                Gerenciar materiais
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              className="text-primary-foreground/80 hover:text-primary-foreground hover:bg-primary-foreground/10"
              onClick={() => navigate("/backoffice")}
              title="Backoffice"
            >
              <LayoutDashboard className="h-4 w-4 mr-1" />
              Backoffice
            </Button>
            <Badge
              variant="secondary"
              className="bg-primary-foreground/20 text-primary-foreground border-0"
            >
              Admin
            </Badge>
          </div>
        </div>
      </header>

      <div className="container mx-auto p-6">
        {/* Mensagem de status */}
        {message && (
          <Card className={`mb-6 border-0 ${message.type === 'success' ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}`}>
            <CardContent className="pt-4">
              <div className="flex items-center gap-2">
                {message.type === 'success' ? (
                  <CheckCircle className="h-5 w-5 text-green-600" />
                ) : (
                  <AlertCircle className="h-5 w-5 text-red-600" />
                )}
                <p className={`text-sm ${message.type === 'success' ? 'text-green-800' : 'text-red-800'}`}>
                  {message.text}
                </p>
              </div>
            </CardContent>
          </Card>
        )}

        <Tabs defaultValue="materials" className="w-full">
          <TabsList className={`grid w-full ${permissions?.can_manage_platform ? "grid-cols-3" : "grid-cols-2"}`}>
            <TabsTrigger value="materials">Gerenciar Materiais</TabsTrigger>
            <TabsTrigger value="courses">Visualizar Cursos</TabsTrigger>
            {permissions?.can_manage_platform && (
              <TabsTrigger value="tokens">Limites de Tokens</TabsTrigger>
            )}
          </TabsList>

          <TabsContent value="materials" className="space-y-6">
            {/* Adicionar Material */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Plus className="h-5 w-5" />
                    Gerenciar Matérias e Materiais
                  </div>
                  {permissions?.can_manage_platform && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setShowNewSubjectForm(!showNewSubjectForm)}
                    >
                      <Plus className="h-4 w-4 mr-2" />
                      Nova Matéria
                    </Button>
                  )}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                {showNewSubjectForm && (
                  <Card className="border-dashed border-2 border-primary/30">
                    <CardContent className="pt-4">
                      <div className="flex gap-3">
                        <Input
                          placeholder="Nome da nova matéria"
                          value={newSubjectName}
                          onChange={(e) => setNewSubjectName(e.target.value)}
                          className="flex-1"
                        />
                        <Button onClick={handleCreateSubject} disabled={isSaving}>
                          {isSaving ? "Criando..." : "Criar"}
                        </Button>
                        <Button
                          variant="outline"
                          onClick={() => setShowNewSubjectForm(false)}
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                )}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="text-sm font-medium mb-2 block">
                      Matéria
                    </label>
                    <select
                      value={selectedCourse}
                      onChange={(e) => handleCourseChange(e.target.value)}
                      className="w-full px-3 py-2 border border-input rounded-md bg-background"
                    >
                      <option value="">Selecione uma matéria</option>
                      {courses.map(course => (
                        <option key={course.course_id} value={course.course_id}>
                          {formatSubjectName(course.course_name)} {course.source === 'filesystem' ? '(Sistema)' : '(SIGAA)'}
                        </option>
                      ))}
                    </select>
                    <p className="text-xs text-muted-foreground mt-1">
                      Matérias do SIGAA aparecem com "(SIGAA)", matérias criadas manualmente com "(Sistema)"
                    </p>
                  </div>

                  <div>
                    <label className="text-sm font-medium mb-2 block">
                      Tipo
                    </label>
                    <select
                      value={newMaterial.tipo}
                      onChange={(e) => setNewMaterial(prev => ({ ...prev, tipo: e.target.value }))}
                      className="w-full px-3 py-2 border border-input rounded-md bg-background"
                    >
                      <option value="PDF">PDF</option>
                      <option value="TXT">TXT</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="text-sm font-medium mb-2 block">
                    Modo de Upload
                  </label>
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant={uploadMode === 'file' ? 'default' : 'outline'}
                      onClick={() => setUploadMode('file')}
                      className="flex-1"
                    >
                      <Upload className="h-4 w-4 mr-2" />
                      Arquivo Local
                    </Button>
                    <Button
                      type="button"
                      variant={uploadMode === 'url' ? 'default' : 'outline'}
                      onClick={() => setUploadMode('url')}
                      className="flex-1"
                    >
                      <FileText className="h-4 w-4 mr-2" />
                      URL Documentação
                    </Button>
                  </div>
                </div>

                {uploadMode === 'file' ? (
                  <div className="space-y-3">
                    <div>
                      <label className="text-sm font-medium mb-2 block">
                        Arquivo Local
                      </label>
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept=".pdf,.txt"
                        onChange={handleFileSelect}
                        className="w-full px-3 py-2 border border-input rounded-md bg-background file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-primary file:text-primary-foreground hover:file:bg-primary/90"
                        disabled={isSaving || !selectedCourse}
                      />
                      <p className="text-xs text-muted-foreground mt-1">
                        Tipos aceitos: PDF, TXT
                      </p>
                      {selectedFile && (
                        <p className="text-xs text-foreground mt-2">
                          Arquivo selecionado: <span className="font-medium">{selectedFile.name}</span>
                        </p>
                      )}
                    </div>

                    <Button
                      onClick={handleFileUpload}
                      disabled={isSaving || !selectedCourse || !selectedFile}
                      className="w-full"
                    >
                      {isSaving ? (
                        <>
                          <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                          Enviando...
                        </>
                      ) : (
                        <>
                          <Upload className="h-4 w-4 mr-2" />
                          Enviar
                        </>
                      )}
                    </Button>
                  </div>
                ) : (
                  <>
                    <div>
                      <label className="text-sm font-medium mb-2 block">
                        Nome do Arquivo (opcional)
                      </label>
                      <Input
                        placeholder="Ex: documentacao-api.pdf"
                        value={newMaterial.nome}
                        onChange={(e) => setNewMaterial(prev => ({ ...prev, nome: e.target.value }))}
                      />
                      <p className="text-xs text-muted-foreground mt-1">
                        Se não informar, usará o nome do arquivo da URL
                      </p>
                    </div>

                    <div>
                      <label className="text-sm font-medium mb-2 block">
                        URL da Documentação
                      </label>
                      <Input
                        placeholder="https://docs.python.org/3/tutorial/index.html"
                        value={newMaterial.url}
                        onChange={(e) => setNewMaterial(prev => ({ ...prev, url: e.target.value }))}
                      />
                      <p className="text-xs text-muted-foreground mt-1">
                        Cole a URL de uma página HTML, PDF ou TXT. O sistema extrai automaticamente o conteúdo de páginas de documentação.
                      </p>
                    </div>

                    <Button
                      onClick={handleUrlUpload}
                      disabled={isSaving || !selectedCourse || !newMaterial.url.trim()}
                      className="w-full"
                    >
                      {isSaving ? (
                        <>
                          <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                          Baixando...
                        </>
                      ) : (
                        <>
                          <Upload className="h-4 w-4 mr-2" />
                          Baixar e Adicionar
                        </>
                      )}
                    </Button>
                  </>
                )}
              </CardContent>
            </Card>

            {/* Lista de Materiais da Matéria Selecionada */}
            {selectedCourseData && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <FileText className="h-5 w-5" />
                    Materiais de {formatSubjectName(selectedCourseData.course_name)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {selectedCourseData.files.length === 0 ? (
                    <p className="text-muted-foreground text-center py-8">
                      Nenhum material cadastrado para esta matéria.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {selectedCourseData.files.map((material, idx) => (
                        <div
                          key={material.id ?? material.name ?? idx}
                          className="flex items-center justify-between p-3 border border-border rounded-lg"
                        >
                          <div className="flex items-center gap-3">
                            <div className="bg-destructive/10 p-2 rounded">
                              <FileText className="h-4 w-4 text-destructive" />
                            </div>
                          <div>
                              <p className="font-medium">{formatFileName(material.nome || material.name || "Arquivo sem nome")}</p>
                              <p className="text-sm text-muted-foreground">{material.tipo || material.file_type || "—"}</p>
                          </div>
                          </div>
                          <Button
                            variant="ghost"
                            size="icon"
                            onClick={() => handleRemoveMaterial(selectedCourse, material.id, material.nome || material.name)}
                            className="text-destructive hover:text-destructive hover:bg-destructive/10"
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </TabsContent>

          <TabsContent value="courses" className="space-y-6">
            {/* Lista de Todos os Cursos */}
            {isLoading ? (
              <Card>
                <CardContent className="pt-6">
                  <div className="text-center">
                    <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
                    <p className="text-muted-foreground">Carregando cursos...</p>
                  </div>
                </CardContent>
              </Card>
            ) : courses.length === 0 ? (
              <Card>
                <CardContent className="pt-6">
                  <div className="text-center py-8">
                    <GraduationCap className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
                    <p className="text-muted-foreground">
                      Nenhum curso encontrado.
                    </p>
                    <p className="text-sm text-muted-foreground/70 mt-2">
                      Execute a sincronização do SIGAA primeiro.
                    </p>
                  </div>
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4">
                {courses.map((course) => (
                  <Card key={course.course_id}>
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between">
                        <span>{formatSubjectName(course.course_name)}</span>
                        <Badge variant="secondary">
                          {course.files.length} material{course.files.length !== 1 ? 's' : ''}
                        </Badge>
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="text-sm text-muted-foreground mb-3">
                        ID: {course.course_id}
                      </p>
                      {course.files.length > 0 && (
                        <div className="space-y-2">
                          <p className="text-sm font-medium">Materiais:</p>
                          <div className="flex flex-wrap gap-2">
                            {course.files.slice(0, 3).map((file) => (
                              <Badge key={file.id} variant="outline" className="text-xs">
                                {file.tipo}
                              </Badge>
                            ))}
                            {course.files.length > 3 && (
                              <Badge variant="outline" className="text-xs">
                                +{course.files.length - 3} mais
                              </Badge>
                            )}
                          </div>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}
          </TabsContent>

          <TabsContent value="tokens" className="space-y-6">
            {/* Autenticação Admin */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Lock className="h-5 w-5" />
                  Autenticação de Admin
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="text-sm font-medium mb-2 block">
                      Usuário Admin
                    </label>
                    <Input
                      type="text"
                      placeholder="admin"
                      value={adminUser}
                      onChange={(e) => setAdminUser(e.target.value)}
                      disabled={userLimits.length > 0}
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium mb-2 block">
                      Senha Admin
                    </label>
                    <Input
                      type="password"
                      placeholder="••••••••"
                      value={adminPassword}
                      onChange={(e) => setAdminPassword(e.target.value)}
                      disabled={userLimits.length > 0}
                    />
                  </div>
                </div>
                <Button
                  onClick={loadUserLimits}
                  disabled={isLoadingLimits || userLimits.length > 0}
                  className="w-full"
                >
                  {isLoadingLimits ? 'Carregando...' : 'Carregar Limites de Usuários'}
                </Button>
                {userLimits.length > 0 && (
                  <Button
                    variant="outline"
                    onClick={() => {
                      setUserLimits([]);
                      setAdminUser("");
                      setAdminPassword("");
                    }}
                    className="w-full"
                  >
                    Desconectar
                  </Button>
                )}
              </CardContent>
            </Card>

            {/* Lista de Usuários e seus Limites */}
            {userLimits.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Users className="h-5 w-5" />
                    Limites de Tokens dos Usuários
                  </CardTitle>
                  <p className="text-sm text-muted-foreground mt-2">
                    Total de usuários: {userLimits.length}
                  </p>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3 max-h-96 overflow-y-auto">
                    {userLimits.map((user) => (
                      <div
                        key={user.user_id}
                        className="flex items-center justify-between p-4 border border-border rounded-lg hover:bg-muted/50 transition"
                      >
                        <div className="flex-1">
                          <p className="font-medium">{user.user_id}</p>
                          <div className="text-sm text-muted-foreground mt-1">
                            <p>
                              Usou hoje: <span className="font-semibold text-foreground">{user.usage_today}/{user.daily_limit}</span> perguntas
                            </p>
                            {user.last_reset_date && (
                              <p className="text-xs mt-1">
                                Último reset: {user.last_reset_date}
                              </p>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {editingUserId === user.user_id ? (
                            <div className="flex items-center gap-2">
                              <Input
                                type="number"
                                min="1"
                                value={newLimitValue}
                                onChange={(e) => setNewLimitValue(parseInt(e.target.value))}
                                className="w-20"
                              />
                              <Button
                                size="sm"
                                variant="default"
                                onClick={() => handleSetLimit(user.user_id, newLimitValue)}
                              >
                                <Save className="h-4 w-4" />
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => setEditingUserId(null)}
                              >
                                <X className="h-4 w-4" />
                              </Button>
                            </div>
                          ) : (
                            <>
                              <div className="text-right">
                                <Badge variant="secondary" className="text-base px-3 py-1">
                                  {user.daily_limit} /dia
                                </Badge>
                              </div>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setEditingUserId(user.user_id);
                                  setNewLimitValue(user.daily_limit);
                                }}
                              >
                                Editar
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => handleResetUsage(user.user_id)}
                                title="Resetar uso diário"
                              >
                                Resetar
                              </Button>
                            </>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

            {userLimits.length === 0 && adminUser && adminPassword && !isLoadingLimits && (
              <Card>
                <CardContent className="pt-6">
                  <div className="text-center py-8">
                    <Users className="h-12 w-12 mx-auto text-muted-foreground/50 mb-4" />
                    <p className="text-muted-foreground">
                      Nenhum usuário encontrado.
                    </p>
                  </div>
                </CardContent>
              </Card>
            )}
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
};

export default Admin;
