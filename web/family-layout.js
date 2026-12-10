/* Deterministic family areas. No names, real-person IDs or inferred marriage status. */
window.GenealogyFamilyLayout = (() => {
  const VERSION=5;
  // x(child) = mean(x(parents)) for singleton families. Orthogonal projection
  // keeps these equations exact; an exact dual active-set solver enforces row gaps.
  // Multi-child families minimize their own parent/child displacement, not
  // distance to a shared row origin. Parents and descendants can both move.
  function alignChildren(layout, people, width, gap, padding, preferences, keepPartners = true, report = {}) {
    const ids = Object.keys(layout.nodes).sort();
    const index = new Map(ids.map((id, i) => [id, i]));
    const count = ids.length;
    const vector = () => Array(count).fill(0);
    const dot = (a, b) => a.reduce((sum, value, i) => sum + value * b[i], 0);
    const basis = [], targets = [], families = new Map();
    for (const person of people.values()) if (person.Mommy || person.Daddy) {
      const key = JSON.stringify([person.Mommy, person.Daddy]);
      if (!families.has(key)) families.set(key, []);
      families.get(key).push(person);
    }
    function equation(normal, target = 0) {
      // Reorthogonalization avoids drift in long, uneven ancestor chains.
      for (let pass = 0; pass < 2; pass++) for (const [j, axis] of basis.entries()) {
        const amount = dot(normal, axis);
        for (let i = 0; i < count; i++) normal[i] -= amount * axis[i];
        target -= amount * targets[j];
      }
      const length = Math.sqrt(dot(normal, normal));
      if (length > 1e-9) { basis.push(normal.map(value => value / length)); targets.push(target / length); }
      else if (Math.abs(target) > 1e-5) throw Error('Sprzeczne ustawienia sąsiedztwa rodzin.');
    }
    for (const children of families.values()) if (children.length === 1) {
      const child = children[0], parents = [child.Mommy, child.Daddy].filter(Boolean), normal = vector();
      normal[index.get(child.id)] = 1;
      for (const parent of parents) normal[index.get(parent)] -= 1 / parents.length;
      equation(normal);
    }
    const policy = layout.layoutPolicy;
    for (const [left, right] of preferences.adjacentParents || []) {
      const normal = vector(); normal[index.get(right)] = 1; normal[index.get(left)] = -1;
      equation(normal, width + gap);
    }
    function project(input) {
      const result = input.slice();
      for (const axis of basis) {
        const amount = dot(result, axis);
        for (let i = 0; i < count; i++) result[i] -= amount * axis[i];
      }
      return result;
    }
    const origin = vector();
    for (const [j, axis] of basis.entries()) for (let i = 0; i < count; i++) origin[i] += targets[j] * axis[i];
    const coordinates = project(ids.map(id => layout.nodes[id].x)).map((x, i) => x + origin[i]);
    const units = new Map(ids.map(id => [id, policy.groups.find(pair => pair.includes(id)) || [id]]));
    const trunks = new Map(ids.map(id => [id, policy.areas[policy.personAreas[id]].path.match(/^root([01]*)/)[1]]));
    function descendants(starts) {
      const found = new Set(starts); let changed = true;
      while (changed) { changed = false; for (const p of people.values()) if (!found.has(p.id) && (found.has(p.Mommy) || found.has(p.Daddy))) { found.add(p.id); changed = true; } }
      return found;
    }
    const outerBranches = (preferences.rightBranches || []).map(({person, after}) => {
      const branch = descendants([person]), family = descendants(after);
      // The moved relative keeps the other parent of his or her descendants: a
      // couple with common children moves as one block, never split by the region
      // the partner was packed into. Only a partner whose children all belong to
      // the branch and whose own parents share no row with the family it moves
      // past; create() repeats the layout without partners if the rows still fail.
      const familyRanks = new Set([...family].map(id => layout.ranks[id]));
      if (keepPartners) for (const child of [...branch]) if (child !== person) for (const parent of [people.get(child).Mommy, people.get(child).Daddy]) {
        if (!parent || branch.has(parent) || family.has(parent)) continue;
        const own = people.get(parent), elders = [own.Mommy, own.Daddy].filter(Boolean);
        const children = [...people.values()].filter(p => p.Mommy === parent || p.Daddy === parent);
        if (children.every(p => branch.has(p.id)) && elders.every(id => !familyRanks.has(layout.ranks[id]))) { branch.add(parent); report.partnersMoved = true; }
      }
      const left = trunks.get(after[0]), right = trunks.get(after[1]); let shared = 0;
      while (shared < Math.min(left.length, right.length) && left[shared] === right[shared]) shared++;
      for (const id of branch) trunks.set(id, left.slice(0, shared) + '1');
      return {person, branch, family};
    });
    function branchBefore(a, b) {
      const left = trunks.get(a), right = trunks.get(b);
      let i = 0;
      while (i < Math.min(left.length, right.length) && left[i] === right[i]) i++;
      return i < Math.min(left.length, right.length) && left[i] === '0';
    }
    function mustPrecede(a, b) {
      return a.some(id => b.some(other => branchBefore(id, other))) ||
        [...people.values()].some(person => a.includes(person.Mommy) && b.includes(person.Daddy)) ||
        (preferences.before || []).some(([left, right]) => a.includes(left) && b.includes(right)) ||
        outerBranches.some(({branch, family}) => a.some(id => family.has(id)) && b.some(id => branch.has(id)));
    }
    function blocks(row) {
      const pending = new Set(row), result = [];
      for (const id of row) if (pending.has(id)) {
        const members = units.get(id).filter(other => pending.has(other));
        for (const member of members) pending.delete(member);
        result.push(members);
      }
      return result;
    }
    // Ancestor regions and mother/father roles are hard precedence constraints.
    // A prefix is not a competing branch: descendants can share an ancestor axis.
    // Parents of exactly one common child who have no children with anyone else.
    // The child stands at their mean, so the consistent seed first tries, row by
    // row and only where the rows still fit, to keep them next to each other: the
    // joint line then does not pass behind an unrelated card. This is
    // spatial only: it never turns them into a confirmed current couple.
    // A child with one listed parent counts as a child with an unknown partner.
    const coParents = new Map();
    for (const person of people.values()) for (const [a, b] of [[person.Mommy, person.Daddy], [person.Daddy, person.Mommy]]) if (a) {
      if (!coParents.has(a)) coParents.set(a, new Set());
      coParents.get(a).add(b || null);
    }
    const singletonParents = new Set([...families.values()].filter(children => children.length === 1 && children[0].Mommy && children[0].Daddy).map(([child]) => child.Mommy + '|' + child.Daddy));
    const soleCoParent = id => {
      const other = coParents.get(id)?.size === 1 && [...coParents.get(id)][0];
      return other && coParents.get(other)?.size === 1 && (singletonParents.has(id + '|' + other) || singletonParents.has(other + '|' + id)) ? other : null;
    };
    function orderedRows(positions, keepCoParents = false) {
      const rows = {};
      for (const [rank, row] of Object.entries(policy.rowOrder)) {
        const groups = blocks(row), sorted = [];
        const predecessors = new Map(groups.map(group => [group, groups.filter(other => other !== group && mustPrecede(other, group))]));
        const mean = group => group.reduce((sum, id) => sum + positions[index.get(id)], 0) / group.length;
        while (sorted.length < groups.length) {
          const ready = groups.filter(group => !sorted.includes(group) && predecessors.get(group).every(other => sorted.includes(other)));
          if (!ready.length) throw Error('Nie można zachować kolejności rodzin. Sprawdź powiązania.');
          ready.sort((a, b) => mean(a) - mean(b) || row.indexOf(a[0]) - row.indexOf(b[0]));
          const partner = keepCoParents && sorted.length && soleCoParent(sorted.at(-1).at(-1));
          sorted.push(ready.find(group => group.length === 1 && group[0] === partner) || ready[0]);
        }
        rows[rank] = sorted.flat();
      }
      return rows;
    }
    let rows = orderedRows(coordinates);
    // Work in the null space of the exact singleton/adjacency equations.
    // A positive quadratic metric keeps family centres together while allowing
    // local deviations required by remarriage and independent branch areas.
    const tangent = [];
    for (let i = 0; i < count; i++) {
      const unit = vector(); unit[i] = 1;
      const axis = project(unit);
      for (let pass = 0; pass < 2; pass++) for (const previous of tangent) {
        const amount = dot(axis, previous);
        for (let j = 0; j < count; j++) axis[j] -= amount * previous[j];
      }
      const length = Math.sqrt(dot(axis, axis));
      if (length > 1e-8) tangent.push(axis.map(value => value / length));
    }
    function familyMetric() {
      const terms = [];
      for (const children of families.values()) {
        const parents = [children[0].Mommy, children[0].Daddy].filter(Boolean);
        const ordered = children.slice().sort((a,b) => rows[layout.ranks[a.id]].indexOf(a.id) - rows[layout.ranks[b.id]].indexOf(b.id));
        const normal = vector();
        for (const parent of parents) normal[index.get(parent)] -= 1 / parents.length;
        normal[index.get(ordered[0].id)] += .5;
        normal[index.get(ordered.at(-1).id)] += .5;
        terms.push({normal, weight: 1});
        // Shorten the fan without forcing every child onto its parent's X.
        for (const child of children) {
          const normal = vector(); normal[index.get(child.id)] = 1;
          for (const parent of parents) normal[index.get(parent)] -= 1 / parents.length;
          terms.push({normal, weight: .01 / children.length});
        }
      }
      const size = tangent.length;
      const matrix = tangent.map((_,i) => tangent.map((_,j) => i === j ? .0001 : 0));
      const rhs = Array(size).fill(0);
      for (const {normal,weight} of terms) {
        const reduced = tangent.map(axis => dot(axis,normal)), offset = dot(normal,origin);
        for (let i=0;i<size;i++) {
          rhs[i] -= weight * reduced[i] * offset;
          for (let j=0;j<=i;j++) matrix[i][j] += weight * reduced[i] * reduced[j];
        }
      }
      for (let i=0;i<size;i++) for (let j=0;j<=i;j++) {
        let value=matrix[i][j];
        for (let k=0;k<j;k++) value-=matrix[i][k]*matrix[j][k];
        matrix[i][j]=i===j?Math.sqrt(Math.max(1e-14,value)):value/matrix[j][j];
      }
      function solve(input) {
        const result=input.slice();
        for(let i=0;i<size;i++){for(let j=0;j<i;j++)result[i]-=matrix[i][j]*result[j];result[i]/=matrix[i][i];}
        for(let i=size-1;i>=0;i--){for(let j=i+1;j<size;j++)result[i]-=matrix[j][i]*result[j];result[i]/=matrix[i][i];}
        return result;
      }
      function expand(reduced) {
        const result=vector();
        for(let j=0;j<size;j++)for(let i=0;i<count;i++)result[i]+=tangent[j][i]*reduced[j];
        return result;
      }
      return {start:expand(solve(rhs)).map((x,i)=>x+origin[i]), response:normal=>expand(solve(tangent.map(axis=>dot(axis,normal))))};
    }
    // Nearest point to `start` (inside the exact equation space) that keeps the
    // given clearances: Goldfarb-Idnani dual active set with the identity metric.
    // In exact arithmetic it ends in finitely many steps, either feasible or with
    // a proof that the clauses contradict the equations; unlike a fixed number of
    // sweeps it does not reject a feasible but ill-conditioned row order (long
    // singleton chains). The step guard only stops floating-point cycling and
    // then reports the order as not verified (null).
    function nearest(start, clauses) {
      const x = start.slice(), active = [], gram = [], factor = [];
      const slack = clause => x[clause.b] - x[clause.a] - width - gap;
      // Cholesky factor of the active normals' Gram matrix: one new row on each
      // addition, refactorized only after a removal.
      function factorRow(i) {
        factor[i] = [];
        for (let j = 0; j <= i; j++) {
          let value = gram[i][j];
          for (let k = 0; k < j; k++) value -= factor[i][k] * factor[j][k];
          factor[i][j] = i === j ? Math.sqrt(Math.max(value, 1e-300)) : value / factor[j][j];
        }
      }
      for (const clause of clauses) clause.lambda = 0;
      for (let guard = 0; guard < 20 * clauses.length + 100; guard++) {
        let added = null, worst = -1e-7;
        for (const clause of clauses) if (!clause.active && slack(clause) < worst) { worst = slack(clause); added = clause; }
        if (!added) break;
        if (added.norm < 1e-12) { guard = Infinity; break; }
        for (;;) {
          const size = active.length, products = active.map(p => dot(p.normal, added.normal)), r = products.slice();
          for (let i = 0; i < size; i++) { for (let j = 0; j < i; j++) r[i] -= factor[i][j] * r[j]; r[i] /= factor[i][i]; }
          for (let i = size - 1; i >= 0; i--) { for (let j = i + 1; j < size; j++) r[i] -= factor[j][i] * r[j]; r[i] /= factor[i][i]; }
          const z = added.normal.slice();
          for (let j = 0; j < size; j++) for (let i = 0; i < count; i++) z[i] -= r[j] * active[j].normal[i];
          const curvature = dot(z, added.normal);
          let partial = Infinity, blocker = -1;
          for (let j = 0; j < size; j++) if (r[j] > 1e-12 && active[j].lambda / r[j] < partial) { partial = active[j].lambda / r[j]; blocker = j; }
          const full = curvature > 1e-9 * added.norm ? -slack(added) / curvature : Infinity;
          if (full === Infinity && blocker < 0) { for (const clause of active) clause.active = false; return null; }
          const amount = Math.min(full, partial);
          if (full < Infinity) for (let i = 0; i < count; i++) x[i] += amount * z[i];
          for (let j = 0; j < size; j++) active[j].lambda -= amount * r[j];
          added.lambda += amount;
          if (full <= partial) {
            for (let j = 0; j < size; j++) gram[j].push(products[j]);
            gram.push([...products, added.norm]);
            active.push(added); added.active = true; factorRow(size);
            break;
          }
          active[blocker].lambda = 0; active[blocker].active = false; active.splice(blocker, 1);
          gram.splice(blocker, 1); for (const row of gram) row.splice(blocker, 1);
          factor.length = 0; for (let i = 0; i < active.length; i++) factorRow(i);
        }
      }
      for (const clause of active) clause.active = false;
      return clauses.every(clause => slack(clause) >= -1e-7) ? x : null;
    }
    function clause(a, b, fixed = false) {
      const difference = vector(); difference[b] = 1; difference[a] = -1;
      const normal = project(difference);
      return {a, b, normal, norm: dot(normal, normal), lambda: 0, fixed};
    }
    const outerClauses = () => outerBranches.flatMap(({person, branch, family}) =>
      [...family].filter(relative => !branch.has(relative)).map(relative => clause(index.get(relative), index.get(person), true)));
    // Rows are sorted one by one, yet a singleton child sits exactly at its
    // parents' mean in the row above. Sorting each row separately can therefore
    // cross neighbouring rows (a child left of its sibling-in-law while their
    // parents stand the other way round). Solve once with only the hard
    // precedences (mother before father, ancestor regions, saved preferences)
    // and the exact child axes, then read every row order off that solution.
    let consistent;
    function consistentRows(keepCoParents) {
      if (consistent !== undefined) return consistent && (keepCoParents ? consistent.keep : consistent.free);
      const hard = outerClauses();
      for (const row of Object.values(projectedRows)) {
        const groups = blocks(row);
        for (const left of groups) for (const right of groups) if (left !== right && mustPrecede(left, right))
          for (const a of left) for (const b of right) hard.push(clause(index.get(a), index.get(b)));
      }
      const solution = nearest(projectedStart, hard);
      if (!solution) return consistent = null;
      const free = orderedRows(solution);
      // Take the co-parent order row by row, only where the rows still fit.
      const keep = orderedRows(solution, true), result = {...free};
      const fits = candidate => nearest(origin, [...Object.values(candidate).flatMap(row => row.slice(1).map((id, j) => clause(index.get(row[j]), index.get(id)))), ...outerClauses()]);
      let changed = false;
      for (const rank of Object.keys(keep)) if (JSON.stringify(keep[rank]) !== JSON.stringify(free[rank])) {
        const candidate = {...result, [rank]: keep[rank]};
        if (fits(candidate)) { result[rank] = keep[rank]; changed = true; }
      }
      consistent = {free, keep: changed ? result : null};
      return keepCoParents ? consistent.keep : free;
    }
    let maxViolation = Infinity;
    const projectedRows = rows, projectedStart = coordinates.slice();
    const seeds = [[() => projectedRows, 1], [() => consistentRows(true), 1], [() => consistentRows(false), 20], [() => orderedRows(ids.map(id => layout.nodes[id].x)), 100], [() => projectedRows, 100]];
    // The projected seed is tried first, so trees whose projected order already
    // fits keep their geometry. Then the cross-row consistent order, then the
    // packed areas and the projection again, in the previous order. Each seed
    // has a bounded exchange search as fallback. All seeds obey the same
    // precedence and couple constraints; no genealogical facts change.
    for (const [seed, attempts] of seeds) {
      rows = seed();
      if (!rows) continue;
      const seen = new Set([JSON.stringify(rows)]);
      for (let attempt = 0; attempt < attempts; attempt++) {
        const clauses = [];
        for (const row of Object.values(rows)) for (let j = 1; j < row.length; j++) clauses.push(clause(index.get(row[j - 1]), index.get(row[j])));
        clauses.push(...outerClauses());
        const found = nearest(origin, clauses);
        if (found) for (let i = 0; i < count; i++) coordinates[i] = found[i];
        else {
          // A rejected order needs multipliers that grow on the conflicting gaps
          // to rank the exchanges below; the exact solver stops with a partial
          // active set instead. Hildreth's dual sweeps from the same origin give
          // that ranking and also accept an order within the old tolerance.
          for (const clause of clauses) clause.lambda = 0;
          for (let i = 0; i < count; i++) coordinates[i] = origin[i];
          for (let iteration = 0; iteration < 5000; iteration++) {
            let step = 0;
            for (const clause of clauses) {
              if (clause.norm < 1e-12) continue;
              const {a, b, normal, norm} = clause;
              const next = Math.max(0, clause.lambda + (width + gap - coordinates[b] + coordinates[a]) / norm);
              const delta = next - clause.lambda;
              clause.lambda = next;
              step = Math.max(step, Math.abs(delta));
              if (delta) for (let i = 0; i < count; i++) coordinates[i] += delta * normal[i];
            }
            maxViolation = Math.max(0, ...clauses.map(({a, b}) => width + gap - coordinates[b] + coordinates[a]));
            if (maxViolation < 1e-7 && step < 1e-7) break;
          }
        }
        maxViolation = Math.max(0, ...clauses.map(({a, b}) => width + gap - coordinates[b] + coordinates[a]));
        if (maxViolation < 1e-5) break;
        const movable = clauses.filter(({a, b, fixed}) => {
          const left = units.get(ids[a]), right = units.get(ids[b]);
          return !fixed && !left.some(id => right.includes(id)) && !mustPrecede(left, right);
        }).sort((a, b) => b.lambda - a.lambda);
        let exchanged = false;
        for (const clause of movable) {
          const rank = layout.ranks[ids[clause.a]], row = rows[rank];
          const left = blocks(row).find(group => group.includes(ids[clause.a]));
          const right = blocks(row).find(group => group.includes(ids[clause.b]));
          const next = row.slice(), start = row.indexOf(left[0]);
          next.splice(start, left.length + right.length, ...right, ...left);
          const candidate = {...rows, [rank]: next}, signature = JSON.stringify(candidate);
          if (seen.has(signature)) continue;
          seen.add(signature); rows = candidate; exchanged = true; break;
        }
        if (!exchanged) break;
      }
      if (maxViolation < 1e-5) break;
    }
    if (maxViolation > 1e-5) throw Error('Nie można wyrównać rodzin bez nakładania kart. Sprawdź powiązania.');
    const metric=familyMetric(), refined=metric.start.slice(), constraints=[];
    function clearance(a,b) {
      const difference=vector();difference[b]=1;difference[a]=-1;
      const response=metric.response(difference);
      constraints.push({a,b,response,norm:dot(difference,response),lambda:0});
    }
    for(const row of Object.values(rows))for(let j=1;j<row.length;j++)clearance(index.get(row[j-1]),index.get(row[j]));
    for(const {person,branch,family} of outerBranches)for(const relative of family)if(!branch.has(relative))clearance(index.get(relative),index.get(person));
    // Primal active-set QP: start from the verified feasible row layout.
    // Unlike dual coordinate sweeps this also converges for broad, uneven trees
    // with a very small compactness weight and long exact singleton chains.
    for(let i=0;i<count;i++)refined[i]=coordinates[i];
    const active=[];
    let converged=false;
    for(let iteration=0;iteration<10*(count+constraints.length);iteration++) {
      const factor=active.map(()=>Array(active.length).fill(0)),rhs=[];
      for(let i=0;i<active.length;i++) {
        const a=constraints[active[i]];
        rhs[i]=width+gap-metric.start[a.b]+metric.start[a.a];
        for(let j=0;j<=i;j++) {
          const b=constraints[active[j]];
          let value=b.response[a.b]-b.response[a.a];
          for(let k=0;k<j;k++)value-=factor[i][k]*factor[j][k];
          if(i===j&&value<1e-9)throw Error('Zależne ograniczenia układu rodzin.');
          factor[i][j]=i===j?Math.sqrt(value):value/factor[j][j];
        }
      }
      const multipliers=rhs.slice();
      for(let i=0;i<active.length;i++){for(let j=0;j<i;j++)multipliers[i]-=factor[i][j]*multipliers[j];multipliers[i]/=factor[i][i];}
      for(let i=active.length-1;i>=0;i--){for(let j=i+1;j<active.length;j++)multipliers[i]-=factor[j][i]*multipliers[j];multipliers[i]/=factor[i][i];}
      const optimum=metric.start.slice();
      for(let j=0;j<active.length;j++)for(let i=0;i<count;i++)optimum[i]+=constraints[active[j]].response[i]*multipliers[j];
      const direction=optimum.map((x,i)=>x-refined[i]);
      if(Math.max(...direction.map(Math.abs))<1e-6) {
        const minimum=Math.min(0,...multipliers);
        if(minimum>=-1e-7){converged=true;break;}
        active.splice(multipliers.indexOf(minimum),1);continue;
      }
      let amount=1,blocker=-1;
      for(let j=0;j<constraints.length;j++) {
        if(active.includes(j)||constraints[j].norm<1e-9)continue;
        const {a,b}=constraints[j],slope=direction[b]-direction[a];
        if(slope>=-1e-7)continue;
        const allowed=Math.max(0,(refined[b]-refined[a]-width-gap)/-slope);
        if(allowed<amount){amount=allowed;blocker=j;}
      }
      for(let i=0;i<count;i++)refined[i]+=amount*direction[i];
      if(blocker>=0)active.push(blocker);
    }
    const residual=Math.max(0,...constraints.map(({a,b})=>width+gap-refined[b]+refined[a]));
    if(!converged||residual>1e-5)throw Error('Nie można rozmieścić obszarów dzieci. Sprawdź powiązania.');
    for(let i=0;i<count;i++)coordinates[i]=refined[i];
    // Uniform expansion absorbs floating point gap error and preserves all axes.
    for (let i = 0; i < count; i++) coordinates[i] *= 1 + 1e-7;
    const offset = padding - Math.min(...coordinates);
    for (let i = 0; i < count; i++) layout.nodes[ids[i]].x = coordinates[i] + offset;
    policy.rowOrder = rows;
    for (const area of Object.values(policy.areas)) {
      const members = ids.filter(id => {
        const path = policy.areas[policy.personAreas[id]].path;
        return path === area.path || ['0', '1', '/'].some(suffix => path.startsWith(area.path + suffix));
      });
      area.left = Math.min(...members.map(id => layout.nodes[id].x));
      area.right = Math.max(...members.map(id => layout.nodes[id].x + width));
    }
    layout.width = Math.max(...coordinates) + offset + width + padding;
  }
  function create(data, presentation={}, metrics=window.GenealogyCardMetrics){
    const {width:W,height:H,gap:GAP}=metrics,LEVEL=metrics.level||H+108,PAD=64;
    const P=new Map(data.people.map(p=>[p.id,p]));
    const raw=presentation?.layout||{}, preferences={};
    const validPair=pair=>Array.isArray(pair)&&pair.length===2&&pair[0]!==pair[1]&&pair.every(id=>P.has(id));
    preferences.adjacentParents=(raw.adjacentParents||[]).filter(validPair);
    preferences.before=(raw.before||[]).filter(validPair);
    preferences.rightBranches=(raw.rightBranches||[]).filter(item=>P.has(item.person)&&validPair(item.after));
    if(P.size!==data.people.length||!P.has(data.rootPersonId))throw Error('Nieprawidłowe identyfikatory osób.');
    const links=new Map([...P.keys()].map(id=>[id,new Map()])),siblings=new Map([...P.keys()].map(id=>[id,new Set()])),children=new Map([...P.keys()].map(id=>[id,[]]));
    const relations=new Map(),current=new Map([...P.keys()].map(id=>[id,[]]));
    const key=(a,b)=>[a,b].sort().join('|');
    function connect(a,b,delta,type){if(!P.has(a)||!P.has(b)||a===b)throw Error('Nieprawidłowe powiązania rodzinne.');links.get(a).set(b,{delta,type});links.get(b).set(a,{delta:-delta,type});}
    for(const p of P.values())for(const field of ['Mommy','Daddy'])if(p[field]){connect(p.id,p[field],1,'parent');children.get(p[field]).push(p.id);}
    function sibling(a,b){siblings.get(a).add(b);siblings.get(b).add(a);connect(a,b,0,'sibling');}
    for(const p of P.values())for(const id of p.siblings||[])sibling(p.id,id);
    for(const ids of children.values())for(let i=0;i<ids.length;i++)for(let j=i+1;j<ids.length;j++)sibling(ids[i],ids[j]);
    for(const r of data.relationships){const[a,b]=r.personIds;connect(a,b,0,'spouse');relations.set(key(a,b),r);if(r.status==='trwa'){current.get(a).push(b);current.get(b).push(a);}}
    if([...current.values()].some(ids=>ids.length>1))throw Error('Więcej niż jedno potwierdzone aktualne małżeństwo. Sprawdź statusy.');
    const ranks={},connected=new Set();
    function rankComponent(start,main=false){ranks[start]=0;const queue=[start];for(let i=0;i<queue.length;i++){const id=queue[i];if(main)connected.add(id);for(const[next,edge]of links.get(id)){const rank=ranks[id]+edge.delta;if(ranks[next]===undefined){ranks[next]=rank;queue.push(next);}else if(ranks[next]!==rank)throw Error('Powiązania wskazują sprzeczne pokolenia. Sprawdź rodziców i rodzeństwo.');}}}
    rankComponent(data.rootPersonId,true);for(const id of [...P.keys()].sort())if(ranks[id]===undefined)rankComponent(id);
    const min=Math.min(...Object.values(ranks)),max=Math.max(...Object.values(ranks));
    const coords={},areas={},personAreas={},warnings=[],direct=new Set();
    let areaNumber=0;
    const ancestorSet=(start,allowed)=>{const found=new Set(),visit=id=>{if(!id||!allowed.has(id)||found.has(id))return;found.add(id);const p=P.get(id);visit(p.Mommy);visit(p.Daddy);};visit(start);return found;};
    for(const id of ancestorSet(data.rootPersonId,new Set(P.keys())))direct.add(id);
    function category(owner,id){if(current.get(owner).includes(id))return 0;if(siblings.get(owner).has(id))return 1;const r=relations.get(key(owner,id));if(r)return r.status==='rozwiedzeni'||r.status==='zakończone'?4:3;return 2;}
    function pack(focus,members,orientation,path){
      const backbone=ancestorSet(focus,members),paths=new Map(),parentTree=new Map();
      function assign(id,address){if(!id||!backbone.has(id))return;if(paths.has(id)){warnings.push('shared-ancestor');return;}paths.set(id,address);const p=P.get(id),pair={};for(const[field,bit]of [['Mommy','0'],['Daddy','1']])if(p[field]&&backbone.has(p[field])&&!paths.has(p[field])){pair[field]=p[field];assign(p[field],address+bit);}parentTree.set(id,pair);}
      assign(focus,'');
      // Nearest known relative owns a lateral family. A sibling link wins a tie with an unconfirmed spouse.
      const owners=new Map(),queue=[];
      for(const owner of [...backbone].sort())for(const[id]of links.get(owner))if(members.has(id)&&!backbone.has(id))queue.push({id,owner,seed:id,distance:1,priority:category(owner,id)});
      const compare=(a,b)=>a.distance-b.distance||a.priority-b.priority||paths.get(a.owner).length-paths.get(b.owner).length||a.owner.localeCompare(b.owner)||a.seed.localeCompare(b.seed);
      while(queue.length){queue.sort(compare);const item=queue.shift(),old=owners.get(item.id);if(old&&compare(old,item)<=0)continue;owners.set(item.id,item);for(const[id]of links.get(item.id))if(members.has(id)&&!backbone.has(id))queue.push({...item,id,distance:item.distance+1});}
      const groups=new Map();
      for(const[id,item]of owners){const groupKey=item.owner+'|'+item.seed;if(!groups.has(groupKey))groups.set(groupKey,{owner:item.owner,seed:item.seed,priority:category(item.owner,item.seed),members:new Set()});groups.get(groupKey).members.add(id);}
      // Current partners are inseparable even when both are separately connected to the backbone.
      let merged=true;while(merged){merged=false;const all=[...groups.entries()];outer:for(let i=0;i<all.length;i++)for(let j=i+1;j<all.length;j++){const[aKey,a]=all[i],[bKey,b]=all[j];if(a.owner!==b.owner)continue;if([...a.members].some(id=>current.get(id).some(other=>b.members.has(other)))){for(const id of b.members)a.members.add(id);groups.delete(bKey);merged=true;break outer;}}}
      const byOwner=new Map([...backbone].map(id=>[id,[]]));
      for(const group of groups.values())byOwner.get(group.owner).push(group);
      function build(id,side,address){
        const areaId='area_'+areaNumber++,p=P.get(id),parents=parentTree.get(id)||{};
        const mother=parents.Mommy?build(parents.Mommy,'left',address+'0'):null,father=parents.Daddy?build(parents.Daddy,'right',address+'1'):null;
        const attachments=byOwner.get(id).sort((a,b)=>a.priority-b.priority||a.seed.localeCompare(b.seed));
        const local=attachments.map(group=>({...group})),self={self:id,width:W,members:new Set([id])};
        const active=local.filter(unit=>unit.priority===0),siblingsNear=local.filter(unit=>unit.priority===1),far=local.filter(unit=>unit.priority>1);
        let order=side==='left'?[...far.slice().reverse(),...siblingsNear.slice().reverse(),self,...active]:[...active,self,...siblingsNear,...far];
        // Known mother/father roles order the two units, never an assumed gender or surname.
        const preceding=new Map(order.map(unit=>[unit,new Set()]));
        for(const child of P.values())if(child.Mommy&&child.Daddy){const motherUnit=order.find(unit=>unit.members.has(child.Mommy)),fatherUnit=order.find(unit=>unit.members.has(child.Daddy));if(motherUnit&&fatherUnit&&motherUnit!==fatherUnit)preceding.get(fatherUnit).add(motherUnit);}
        const sorted=[];while(sorted.length<order.length){const next=order.find(unit=>!sorted.includes(unit)&&[...preceding.get(unit)].every(before=>sorted.includes(before)));if(!next)throw Error('Nie można zachować kolejności rodziców. Sprawdź powiązania.');sorted.push(next);}order=sorted;
        const selfIndex=order.indexOf(self);
        for(let i=0;i<order.length;i++)if(!order[i].self)order[i].unit=pack(order[i].seed,order[i].members,i<selfIndex?'left':'right',address+'/side/'+order[i].seed);
        const ancestorParts=[mother,father].filter(Boolean);
        const compactRoot=side==='center'&&order.length===1&&mother?.inner&&father?.inner;
        const parts=compactRoot?[mother,father]:side==='left'?[...ancestorParts,...order]:side==='right'?[...order,...ancestorParts]:[...(mother?[mother]:[]),...order,...(father?[father]:[])];
        const width=parts.reduce((sum,part)=>sum+(part.self?W:part.unit?.width||part.width),0)+Math.max(0,parts.length-1)*GAP;
        return {width,inner:side==='left'?order.at(-1)?.self===id:side==='right'?order[0]?.self===id:false,place(left){
          areas[areaId]={left,right:left+width,path:address,focus:id};
          let x=left;
          for(const part of parts){if(part.self){coords[id]=x;personAreas[id]=areaId;x+=W+GAP;}else{const unit=part.unit||part;unit.place(x);x+=unit.width+GAP;}}
          if(compactRoot){coords[id]=(coords[parents.Mommy]+coords[parents.Daddy])/2;personAreas[id]=areaId;}
        }};
      }

      const tree=build(focus,orientation,path);
      // Disconnected members retain their own labelled area rather than being inserted into another family.
      const used=new Set([...backbone,...owners.keys()]),remaining=[...members].filter(id=>!used.has(id)).sort(),extra=[];
      while(remaining.length){const start=remaining[0],component=new Set(),todo=[start];while(todo.length){const id=todo.shift();if(component.has(id))continue;component.add(id);for(const[next]of links.get(id))if(remaining.includes(next)&&!component.has(next))todo.push(next);}extra.push(pack(start,component,'right',path+'/disconnected/'+start));for(const id of component)remaining.splice(remaining.indexOf(id),1);}
      return {width:tree.width+extra.reduce((sum,u)=>sum+u.width+W,0),place(left){tree.place(left);let x=left+tree.width+W;for(const unit of extra){unit.place(x);x+=unit.width+W;}}};
    }
    const tree=pack(data.rootPersonId,new Set(P.keys()),'center','root');tree.place(PAD);
    const nodes=Object.fromEntries([...P.keys()].map(id=>[id,{x:coords[id],y:PAD+(max-ranks[id])*LEVEL,w:W,h:H}]));
    const branches={};for(const id of P.keys()){const path=areas[personAreas[id]].path;branches[id]=id===data.rootPersonId?'root':path.startsWith('root0')?'mother':path.startsWith('root1')?'father':'other';}
    const edges=[],families=new Map();
    for(const p of P.values())if(p.Mommy||p.Daddy){const pair=JSON.stringify([p.Mommy,p.Daddy]);if(!families.has(pair))families.set(pair,{mom:p.Mommy,dad:p.Daddy,children:[]});families.get(pair).children.push(p.id);}
    let index=0;for(const family of families.values()){const id='family_'+index++;for(const parent of [family.mom,family.dad].filter(Boolean))edges.push({kind:'parent',tail:parent,head:id,paths:[],labels:[]});for(const child of family.children)edges.push({kind:'parent',tail:id,head:child,paths:[],labels:[]});}
    const seen=new Set();for(const p of P.values())for(const other of p.siblings||[]){const pair=key(p.id,other);if(seen.has(pair))continue;seen.add(pair);const q=P.get(other);if(![p.Mommy,p.Daddy].filter(Boolean).some(parent=>parent===q.Mommy||parent===q.Daddy))edges.push({kind:'sibling',tail:p.id,head:other,paths:[],labels:[]});}
    for(const r of data.relationships)edges.push({kind:'marriage',tail:r.personIds[0],head:r.personIds[1],relationshipId:r.id,status:r.status,paths:[],labels:[{text:r.status==='rozwiedzeni'?'rozwód':r.previousRelationshipId?'późniejsze małżeństwo':'małżeństwo',x:0,y:0}]});
    const rowOrder={};for(const[id,rank]of Object.entries(ranks)){rowOrder[rank]||=[];rowOrder[rank].push(id);}for(const ids of Object.values(rowOrder))ids.sort((a,b)=>nodes[a].x-nodes[b].x);
    const pairs=data.relationships.filter(r=>r.status==='trwa').map(r=>r.personIds);
    const groups=pairs.map(pair=>pair.slice().sort((a,b)=>nodes[a].x-nodes[b].x));
    const accepted=[];
    for(const pair of preferences.adjacentParents){
      const rolesMatch=ranks[pair[0]]===ranks[pair[1]]&&data.people.some(p=>p.Mommy===pair[0]&&p.Daddy===pair[1]);
      const conflicts=data.relationships.some(r=>r.personIds.some(id=>pair.includes(id))&&(r.status==='trwa'&&!r.personIds.every(id=>pair.includes(id))||r.personIds.every(id=>pair.includes(id))&&['rozwiedzeni','zakończone'].includes(r.status)));
      // A newer browser edit to family facts outranks an old display preference.
      if(!rolesMatch||conflicts){warnings.push('stale-display-adjacency');continue;}
      if(!groups.some(group=>pair.every(id=>group.includes(id)))){if(groups.some(group=>group.some(id=>pair.includes(id))))throw Error('Sprzeczne grupy rodzinne.');groups.push(pair.slice());}
      accepted.push(pair);
    }
    preferences.adjacentParents=accepted;
    const result={nodes,edges,ranks,branches,direct:[...direct].sort(),generations:max-min+1,width:tree.width+2*PAD,height:(max-min)*LEVEL+H+2*PAD,disconnectedPeople:[...P.keys()].filter(id=>!connected.has(id)),layoutPolicy:{version:VERSION,areas,personAreas,rowOrder,pairs,groups},layoutWarnings:[...new Set(warnings)]};
    // A moved partner is a display choice: if the rows cannot hold it, lay the
    // tree out as before without it instead of failing.
    const saved=JSON.stringify({x:Object.fromEntries(Object.entries(nodes).map(([id,n])=>[id,n.x])),layoutPolicy:result.layoutPolicy,width:result.width});
    const report={};
    try{alignChildren(result,P,W,GAP,PAD,preferences,true,report);}
    catch(error){
      if(!report.partnersMoved)throw error;
      const before=JSON.parse(saved);for(const [id,x] of Object.entries(before.x))nodes[id].x=x;
      result.layoutPolicy=before.layoutPolicy;result.width=before.width;
      alignChildren(result,P,W,GAP,PAD,preferences,false);
    }
    result.edges=window.GenealogyRouting.routeEdges(nodes,edges,metrics.routing);
    return result;
  }
  return {create,version:VERSION};
})();
