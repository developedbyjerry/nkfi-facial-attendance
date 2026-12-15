<script lang="ts">
  import type { DepartmentRef } from "../lib/api";

  let { department }: { department: DepartmentRef } = $props();
</script>

<h1>{department.name}</h1>
<p class="lede">You're logged in as this Department's HOD.</p>
<ul class="register upcoming" aria-label="Coming next">
  <li>
    <span class="line-name">Semester and Courses</span><span class="line-note">Next update</span>
  </li>
  <li>
    <span class="line-name">Students and Face Enrollment</span><span class="line-note">
      Next update
    </span>
  </li>
  <li>
    <span class="line-name">Attendance and Exam Eligibility</span><span class="line-note">
      Later
    </span>
  </li>
</ul>
