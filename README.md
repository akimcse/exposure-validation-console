# Exposure Validation Console

Defender EASM에서 발견한 **외부 노출 호스트**를 허가된 범위 안에서 추려 소유권 검증 → Microsoft Perception **웹 앱 모의침투(Web App Pen Test)** 세션 → 결과 리포트까지 한 화면에서 추적하는 로컬 운영 콘솔입니다.

*A local operator console that takes externally exposed hosts discovered by Microsoft Defender EASM, keeps them inside an explicitly authorized scope, tracks ownership verification, and drives Microsoft Perception web app pen test sessions through its MCP server, from queue to evidence. Python standard library only.*

> **허가된 대상에만 사용하세요.** 이 도구는 실제 테스트 트래픽을 발생시키는 에이전트를 호출합니다. 소유하고 있거나 명시적으로 테스트 권한을 받은 도메인에서만, 승인된 테스트 기간과 모니터링·중단 절차를 갖춘 상태에서 사용하세요. EASM에서 위험도가 높게 나왔다는 사실이 테스트 허가를 뜻하지 않습니다.

## 무엇을 하나

```
Defender EASM ──▶ 허가 범위 필터 ──▶ 대상 레지스트리 ──▶ (포털) Approved targets 등록 + DNS 검증
 (High 인사이트 /     authorized_domains      unverified → pending_dns        │
  인벤토리)            밖은 out_of_scope        → verified                      ▼
                                                              Perception MCP: start_session
                                                              (red-web-pentest) ──▶ 진행/결과 추적
```

- **두 가지 동기화 모드**: 고위험 인사이트가 붙은 호스트(`high-risk`), 허가 범위 안의 확정 호스트 전체(`inventory`), 둘 다(`both`). 미리보기로 저장 없이 결과를 확인할 수 있습니다.
- **허가 범위 게이트**: `authorized_domains` 밖의 호스트는 등록·검증·세션 시작이 모두 차단됩니다.
- **소유권 검증 흐름**: Perception API/MCP에는 Approved targets 등록·조회 기능이 없어서, 이 콘솔은 CSV 내보내기와 포털에서 확인한 결과의 반영(레지스트리 상태 관리)을 맡습니다.
- **세션 추적**: 상태 폴링, 계획 승인/입력 대기 알림, 완료 시 리포트(Markdown) 저장과 화면 렌더링.
- **활동 로그**: 동작마다 호출한 외부 API·MCP 도구(엔드포인트, 필터, 상태 코드, 소요 시간)를 기록합니다. 토큰과 요청 본문은 기록하지 않습니다.
- **EASM 워크스페이스 고정**: 승인된 도메인이 시딩된 워크스페이스 하나만 사용하도록 코드 수준에서 고정합니다.

## 요구 사항

- Python 3.10+ (외부 패키지 없음)
- Azure CLI(`az`) 로그인. **사용자 위임 토큰만** 지원합니다(Perception MCP/Graph API는 앱 전용 인증 미지원).
  - EASM: `https://easm.defender.microsoft.com/.default`
  - Perception MCP: `https://api.securitycopilot.microsoft.com/Perception.Operate.All`
- Defender EASM 워크스페이스, Perception 온보딩과 Web App Pen Test Agent 사용 권한(현재 제한적 공개 미리 보기). Approved targets 등록과 DNS TXT 검증은 포털에서 Security Administrator가 수행합니다.

## 설정

```powershell
copy config.example.json config.json          # 값 채우기 (authorized_domains 포함)
copy pinned_easm.example.json pinned_easm.json # 승인된 EASM 워크스페이스 값 채우기
az login --tenant <tenant-id>
python cli.py check
```

`config.json`과 `pinned_easm.json`, `outputs/`는 `.gitignore`에 포함되어 있어 커밋되지 않습니다.

| 키 | 설명 |
|---|---|
| `easm.*` | 워크스페이스 위치(`tenant_id`, `subscription_id`, `resource_group`, `workspace_name`, `region`), `allowed_kinds`, `inventory_state` |
| `perception.*` | `tenant_id`, `subscription_id`(az 계정 선택용), `mcp_url`, `playbook_unique_name`, `action_approval`, `default_exclusions`, `max_sessions_per_run` |
| `authorization.*` | `authorized_domains`(허용 도메인과 그 하위 호스트), `require_scope_match` |
| `storage.*` | `registry_db`(SQLite), `reports_dir` |

환경 변수 `EASM_ACCESS_TOKEN`, `PERCEPTION_MCP_ACCESS_TOKEN`으로 토큰을 직접 지정할 수도 있습니다.

### EASM 워크스페이스 고정

`pinned_easm.json`에 적힌 워크스페이스가 아니면 토큰 발급이나 API 호출 **전에** 거부합니다. 일반 설정 파일로는 바꿀 수 없고, 파일이 없거나 placeholder이면 실행하지 않습니다(fail closed).

### 승인 모드

`perception.action_approval`이 Perception의 `action-approval` 입력으로 전달됩니다.

| 값 | 동작 |
|---|---|
| `required` (예제 기본값) | 중요·위험 동작 전에 포털에서 사람이 승인해야 합니다. |
| `not-required` | 자동 모드. 테스트 계획이 자동 승인되며 세션이 시작되면 바로 능동 테스트가 진행됩니다. 대상 승인(DNS 소유권 검증)은 Perception이 계속 강제합니다. |

화면에서는 바꿀 수 없고 설정 파일 값만 따릅니다. 자동 모드는 사람의 계획 검토를 없애므로, 허가된 대상에서만 사용하세요.

## 대시보드

```powershell
python dashboard.py -c config.json        # http://127.0.0.1:8765/  (--port, --no-open)
```

| 화면 | 내용 |
|---|---|
| 개요 | 지표, 처리 필요 항목, 워크플로 현황, 최근 세션·활동 |
| 노출 자산 | 검색·필터·정렬이 되는 자산 큐, 일괄 검증/삭제, 동기화(모드 선택·미리보기), CSV 내보내기, 상세 패널(취약점·세션·활동·진행 절차) |
| 검증 세션 | 세션 상태, 승인/입력 대기, 결과 리포트 보기 |
| 활동 로그 | 모든 동작과 호출한 API·MCP 내역 |
| 연결 및 정책 | EASM·Perception 연결 상태, 허가 범위와 적용 중인 안전 장치 |

- 세션 시작은 호스트 단위로만 가능하고, 실행 계획을 보여준 뒤 **호스트명을 직접 입력**해야 시작됩니다. 같은 호스트에 진행 중인 세션이 있으면 시작되지 않습니다.
- Perception은 위임 토큰만 받기 때문에 서버에 배포하지 않고 **운영자의 로그인 세션으로 로컬 실행**합니다.
- 보안: `127.0.0.1` 바인딩, 실행마다 새로 발급되는 토큰, Host/Origin/Content-Type 검증, 인라인 스크립트·스타일 없는 CSP, 외부 값은 DOM 노드로만 렌더링. 포트가 이미 사용 중이면 시작을 거부합니다.

## CLI

```powershell
python cli.py check                                   # EASM·Perception 연결과 playbook 상태 확인
python cli.py sync [--mode high-risk|inventory|both] [--dry-run]
python cli.py list-targets [--status unverified|pending_dns|verified|excluded|out_of_scope]
python cli.py add-target <host> --notes "승인 근거"    # authorized_domains 안의 호스트만
python cli.py export-csv [--mark-pending]             # 미검증 호스트 → Approved targets 업로드용 CSV
python cli.py verify-target <host> [--check-dns]      # 포털에서 Verified 확인 후 상태 반영
python cli.py delete-target <host>                    # 목록에서 삭제 (다음 동기화 때 다시 등록될 수 있음)
python cli.py run [--host <host>] [--execute]         # 기본은 계획만 출력(dry-run)
python cli.py poll [--session-id <id>]                # 상태 확인과 리포트 저장
```

## 워크플로

1. `sync`로 호스트를 가져옵니다. 허가 범위 밖 호스트는 `out_of_scope`로 분리됩니다.
2. `export-csv`로 미검증 호스트를 내려받아 Defender 포털 **Perception > Agents > Web App Pen Test Agent > Approved targets**에 업로드하고, 호스트별로 `_msft-verify.<host>` TXT 레코드를 게시한 뒤 **Verify**를 실행합니다.
3. 포털에서 Verified를 확인하고 `verify-target`(또는 대시보드의 검증 처리)으로 반영합니다.
4. `run --execute`(또는 대시보드의 세션 시작)로 `red-web-pentest` 세션을 시작합니다.
5. `poll`이 상태를 추적하고, 완료되면 요약과 리포트를 `outputs/reports`에 저장합니다.

## 알려진 제약

- Perception API/MCP로는 **Approved targets 조회·등록·검증을 할 수 없어서** 소유권 검증은 사람이 포털에서 수행해야 합니다.
- 에이전트는 미리 보기 상태이며 API/MCP 스펙이 바뀔 수 있습니다. EASM API는 `2024-10-01-preview`, Perception Graph API는 베타입니다.
- 이 콘솔은 playbook이 문서화한 입력(`target`, `target-exclusions`, `attack-category`, `action-approval`)만 전달합니다.
- 자동화된 테스트 스위트는 아직 없습니다.

## 프로젝트 구조

```
cli.py                      CLI 진입점
dashboard.py                로컬 대시보드 서버 (API, 보안 가드, 정적 파일)
dashboard/                  index.html, app.js, app.css, theme.js
orchestrator/
  auth.py                   az CLI 위임 토큰 발급
  easm_client.py            Defender EASM Data Plane 클라이언트 (요약/스냅샷/인벤토리)
  perception_mcp.py         Perception MCP (Streamable HTTP/SSE) 클라이언트
  pipeline.py               동기화·실행·폴링 오케스트레이션
  registry.py               SQLite 대상·세션 레지스트리
  policy.py                 EASM 워크스페이스 고정
  trace.py                  외부 호출 추적 (활동 로그용)
```

## 라이선스

[MIT](LICENSE)
