"""Generate a six-axis GitHub activity SVG; standard library only."""
import datetime as dt
import json
import math
import os
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
QUERY = '''query($login:String!, $from:DateTime!, $to:DateTime!, $cursor:String) {
 user(login:$login) {
  contributionsCollection(from:$from,to:$to) {
   totalCommitContributions totalIssueContributions totalPullRequestContributions
   totalPullRequestReviewContributions
   totalRepositoriesWithContributedCommits totalRepositoriesWithContributedIssues
   totalRepositoriesWithContributedPullRequests totalRepositoriesWithContributedPullRequestReviews
  }
  repositories(first:100,after:$cursor,ownerAffiliations:[OWNER],privacy:PUBLIC) {
   nodes { stargazerCount isFork }
   pageInfo { hasNextPage endCursor }
  }
 }
}'''
REPO_QUERY = '''query($login:String!, $from:DateTime!, $to:DateTime!) {
 user(login:$login) { contributionsCollection(from:$from,to:$to) {
  commitContributionsByRepository(maxRepositories:100) { repository { id } }
  issueContributionsByRepository(maxRepositories:100) { repository { id } }
  pullRequestContributionsByRepository(maxRepositories:100) { repository { id } }
  pullRequestReviewContributionsByRepository(maxRepositories:100) { repository { id } }
 } }
}'''

def graphql(query, variables):
    req = Request('https://api.github.com/graphql', data=json.dumps({'query':query,'variables':variables}).encode(), headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'Content-Type':'application/json','User-Agent':'github-profile-radar'}, method='POST')
    with urlopen(req, timeout=60) as response:
        result=json.load(response)
    if result.get('errors'):
        raise RuntimeError(str(result['errors']))
    return result['data']['user']

def collect():
    now=dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    variables={'login':os.environ.get('GITHUB_USER','shubham-farswan'),'from':(now-dt.timedelta(days=365)).isoformat(),'to':now.isoformat()}
    user=graphql(QUERY,{**variables,'cursor':None})
    c=user['contributionsCollection']
    stars=0
    while True:
        page=user['repositories']
        stars+=sum(n['stargazerCount'] for n in page['nodes'])
        if not page['pageInfo']['hasNextPage']: break
        user=graphql(QUERY,{**variables,'cursor':page['pageInfo']['endCursor']})
    groups=graphql(REPO_QUERY,variables)['contributionsCollection']
    repos={item['repository']['id'] for group in groups.values() for item in group}
    capped=any(len(group)>=100 for group in groups.values())
    return [c['totalCommitContributions'],c['totalIssueContributions'],c['totalPullRequestContributions'],c['totalPullRequestReviewContributions'],len(repos),stars],capped

def render(values=None,capped=False):
    labels=['Commits','Issues','Pull requests','Reviews','Repositories','Stars']
    cx,cy,r=320,220,145
    ceiling=10**max(2,math.ceil(math.log10(1+max(values or [0]))))
    def point(i,f):
        a=i*math.pi/3
        return cx+r*f*math.sin(a),cy-r*f*math.cos(a)
    def polygon(factors): return ' '.join(f'{x:.2f},{y:.2f}' for x,y in (point(i,f) for i,f in enumerate(factors)))
    out=['<svg xmlns="http://www.w3.org/2000/svg" width="640" height="440" viewBox="0 0 640 440" role="img" aria-labelledby="title desc">','<title id="title">GitHub activity radar</title>', '<desc id="desc">'+ ('; '.join(f'{k}: {v}' for k,v in zip(labels,values)) if values is not None else 'Awaiting first successful workflow')+'</desc>', '<style>text{font-family:system-ui,sans-serif;fill:#57606a} .value{fill:#1a7f37;font-weight:600} @media(prefers-color-scheme:dark){text{fill:#adbac7}.value{fill:#56d364}}</style>']
    for tick in [10**i for i in range(int(math.log10(ceiling))+1)]:
        f=math.log10(1+tick)/math.log10(1+ceiling)
        out.append(f'<polygon points="{polygon([f]*6)}" fill="none" stroke="#8b949e" stroke-opacity=".65" stroke-dasharray="4 4"/>')
        out.append(f'<text x="328" y="{cy-r*f+4:.2f}" font-size="10">{tick:,}</text>')
    for i,label in enumerate(labels):
        x,y=point(i,1); lx,ly=point(i,1.23)
        out.append(f'<line x1="{cx}" y1="{cy}" x2="{x}" y2="{y}" stroke="#8b949e" stroke-opacity=".55" stroke-dasharray="4 4"/>')
        anchor='middle' if i in (0,3) else ('start' if i in (1,2) else 'end')
        val='—' if values is None else f'{values[i]:,}'+('+' if i==4 and capped else '')
        out.append(f'<text x="{lx}" y="{ly-5}" text-anchor="{anchor}" font-size="14">{label}</text><text class="value" x="{lx}" y="{ly+13}" text-anchor="{anchor}" font-size="14">{val}</text>')
    if values is not None:
        factors=[math.log10(1+v)/math.log10(1+ceiling) for v in values]
        out.append(f'<polygon points="{polygon(factors)}" fill="#2da44e" fill-opacity=".23" stroke="#2da44e" stroke-width="2.5"/>')
        for i,f in enumerate(factors):
            x,y=point(i,f);out.append(f'<circle cx="{x}" cy="{y}" r="3" fill="#2da44e"/>')
    out.append('<text x="320" y="418" text-anchor="middle" font-size="11">'+('Last 365 days · lifetime public stars · log scale' if values is not None else 'Awaiting first successful workflow')+'</text></svg>')
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    import sys
    svg=render() if '--placeholder' in sys.argv else render(*collect())
    path=ROOT/'assets/activity-radar.svg';path.parent.mkdir(exist_ok=True);path.write_text(svg,encoding='utf-8')
