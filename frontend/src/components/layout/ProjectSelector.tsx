import { useQuery } from '@tanstack/react-query';
import { FolderKanban, Plus } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useDprSession } from '../../context/DprSessionContext';
import {
  listProjects,
  PROJECTS_API_AVAILABLE,
} from '../../services/projectService';

const PROJECT_SUBROUTES = [
  'documents',
  'extraction',
  'findings',
  'evidence',
  'comparison',
  'review',
  'reports',
  'risks',
];

export function ProjectSelector() {
  const { activeProjectId, setActiveProjectId, backendOnline, currentUser } =
    useDprSession();
  const { pathname } = useLocation();
  const navigate = useNavigate();

  const projectsQuery = useQuery({
    queryKey: ['projects', currentUser?.id ?? 'anon'],
    queryFn: ({ signal }) => listProjects(signal),
    retry: false,
    enabled:
      PROJECTS_API_AVAILABLE && Boolean(currentUser) && backendOnline === true,
  });

  const projects = projectsQuery.data ?? [];

  const handleProjectChange = (nextProjectId: string) => {
    setActiveProjectId(nextProjectId);
    const parts = pathname.split('/').filter(Boolean);
    if (parts[0] === 'projects' && parts[1] && parts[1] !== 'new') {
      const rest = parts.slice(2);
      if (rest.length > 0 && PROJECT_SUBROUTES.includes(rest[0])) {
        navigate(`/projects/${nextProjectId}/${rest.join('/')}`);
      } else {
        navigate(`/projects/${nextProjectId}`);
      }
    }
  };

  return (
    <div className="flex min-w-0 items-center gap-1.5">
      <div
        className="flex min-w-0 items-center gap-1.5 rounded-md border border-slate-300 bg-slate-50 px-2.5 py-1.5"
        title="Active workspace or DPR project"
      >
        <FolderKanban className="h-3.5 w-3.5 shrink-0 text-slate-500" />
        <label htmlFor="project-selector" className="sr-only">
          Active DPR Workspace
        </label>
        <select
          id="project-selector"
          value={activeProjectId}
          onChange={(e) => handleProjectChange(e.target.value)}
          className="max-w-[155px] truncate bg-transparent text-xs font-medium text-slate-800 focus:outline-none sm:max-w-[200px]"
        >
          <option value="default">Temporary session</option>
          {projects.map((proj) => (
            <option key={proj.project_id} value={proj.project_id}>
              {proj.nh_number} — {proj.name}
            </option>
          ))}
        </select>
      </div>

      <Link
        to="/projects/new"
        title="Create new DPR project"
        className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
      >
        <Plus className="h-3.5 w-3.5" />
        <span className="hidden sm:inline">New Project</span>
      </Link>
    </div>
  );
}
