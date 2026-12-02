"""Existing white Deck primitives, copied without plotting/import execution.
Source: accepted all30 renderer v2. Only PDF basename changes.
"""
import os
import json
NAVY, INK, MUTED, PALE = '#142c45', '#263c50', '#596f82', '#eff4f7'

class Deck:
    def __init__(self, output, data, previews=False):
        # Heavy plotting imports occur only inside the explicit final render.
        os.environ.setdefault('MPLCONFIGDIR', str(output/'mpl-cache'))
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages
        from matplotlib.patches import Rectangle, FancyBboxPatch, FancyArrowPatch
        from matplotlib.font_manager import FontProperties
        self.plt,self.PdfPages=plt,PdfPages
        self.matplotlib_version=matplotlib.__version__
        self.Rectangle,self.Box,self.Arrow=Rectangle,FancyBboxPatch,FancyArrowPatch
        self.Font=FontProperties
        plt.rcParams.update({'font.family':'DejaVu Sans','font.size':16,'pdf.fonttype':42,
            'text.color':INK,'axes.spines.top':False,'axes.spines.right':False})
        self.output,self.data,self.previews=output,data,previews
        self.pages=[]
        self.checks=[]

    def wrapped(self, figure, text, width, size, weight='normal'):
        renderer=figure.canvas.get_renderer()
        properties=self.Font(family='DejaVu Sans',size=size,weight=weight)
        available=width*figure.bbox.width
        result=[]
        for paragraph in str(text).split('\n'):
            current=''
            for word in paragraph.split():
                candidate=(current+' '+word).strip()
                measured=renderer.get_text_width_height_descent(candidate,properties,False)[0]
                if current and measured>available:
                    result.append(current);current=word
                else:
                    current=candidate
            result.append(current)
        return '\n'.join(result)

    def text(self,f,x,y,value,size=18,width=.88,color=INK,weight='normal',**kwargs):
        value=self.wrapped(f,value,width,size,weight)
        t=f.text(x,y,value,fontsize=size,color=color,weight=weight,va='top',**kwargs)
        f._tracked.append(t)
        return t

    def page(self,title,subtitle='',kind='Primary n = 5; fresh workflows'):
        f=self.plt.figure(figsize=(16,9),facecolor='white')
        f._tracked=[];f._title=title;f._kind=kind
        f.add_artist(self.Rectangle((0,.962),1,.038,transform=f.transFigure,facecolor=NAVY,edgecolor='none'))
        self.text(f,.055,.925,title,28,color=NAVY,weight='bold')
        if subtitle:self.text(f,.055,.845,subtitle,15,color=MUTED)
        self.pages.append(f)
        return f

    def bullets(self,f,items,y=.75,gap=.165):
        for title,body in items:
            self.text(f,.065,y,title,20,color=NAVY,weight='bold')
            self.text(f,.075,y-.053,body,17,width=.85)
            y-=gap

    def table(self,f,headers,rows,widths=None,area=(.055,.155,.89,.61),size=14):
        widths=widths or [1/len(headers)]*len(headers)
        matrix=[headers]+rows
        wrapped=[[self.wrapped(f,v,area[2]*widths[j]-.015,size,'bold' if i==0 else 'normal')
                  for j,v in enumerate(row)] for i,row in enumerate(matrix)]
        weights=[max(cell.count('\n')+1 for cell in row)+.8 for row in wrapped]
        total=sum(weights);top=area[1]+area[3]
        for i,row in enumerate(wrapped):
            height=area[3]*weights[i]/total;x=area[0]
            for j,value in enumerate(row):
                width=area[2]*widths[j]
                f.add_artist(self.Rectangle((x,top-height),width,height,transform=f.transFigure,
                    facecolor=NAVY if i==0 else (PALE if i%2 else 'white'),edgecolor='white'))
                t=self.text(f,x+.009,top-.012,value,size,width=width-.018,
                            color='white' if i==0 else INK,weight='bold' if i==0 else 'normal')
                t._cell_bounds=(x,top-height,x+width,top)
                x+=width
            top-=height

    def card(self,f,x,y,w,h,title,body,color='#14877c'):
        f.add_artist(self.Box((x,y),w,h,boxstyle='round,pad=.008',transform=f.transFigure,
                             facecolor=PALE,edgecolor=color,linewidth=1.4))
        self.text(f,x+.016,y+h-.02,title,19,width=w-.032,color=color,weight='bold')
        self.text(f,x+.016,y+h-.085,body,16,width=w-.032)

    def arrow(self,f,a,b,label=None):
        f.add_artist(self.Arrow(a,b,transform=f.transFigure,arrowstyle='-|>',mutation_scale=18,
                               linewidth=1.7,color=MUTED))
        if label:self.text(f,(a[0]+b[0])/2,(a[1]+b[1])/2,label,12,width=.14)

    def save(self):
        path=self.output/'ttg-deep-remote-study.pdf'
        violations=[]
        with self.PdfPages(path) as pdf:
            for i,f in enumerate(self.pages,1):
                footer=self.text(f,.055,.045,'TTG • '+self.data.get('recorded_date','2026-11-15')+' • '+f._kind,10,width=.82,color=MUTED)
                footer._is_footer=True
                number=self.text(f,.94,.045,str(i),10,width=.03,color=MUTED)
                number._is_footer=True
                f.canvas.draw();renderer=f.canvas.get_renderer();W,H=f.bbox.width,f.bbox.height
                checks=[]
                for t in f._tracked:
                    b=t.get_window_extent(renderer);bounds=[b.x0/W,b.y0/H,b.x1/W,b.y1/H]
                    if bounds[0]<.035 or bounds[2]>.965 or bounds[1]<.018 or bounds[3]>.95:
                        violations.append(dict(page=i,kind='slide bounds',text=t.get_text(),bounds=bounds))
                    if not getattr(t,'_is_footer',False) and bounds[1] < .06:
                        violations.append(dict(page=i,kind='footer band',text=t.get_text(),bounds=bounds))
                    if hasattr(t,'_cell_bounds'):
                        x0,y0,x1,y1=t._cell_bounds
                        if bounds[0]<x0-.002 or bounds[2]>x1+.002 or bounds[1]<y0-.003 or bounds[3]>y1+.003:
                            violations.append(dict(page=i,kind='table cell',text=t.get_text(),bounds=bounds))
                    checks.append(dict(text=t.get_text(),bounds=bounds))
                self.checks.append(dict(page=i,title=f._title,passed=not any(v['page']==i for v in violations),footer_exclusion_passed=not any(v['page']==i and v['kind']=='footer band' for v in violations),text=checks))
                pdf.savefig(f)
                if self.previews:f.savefig(self.output/f'slide-{i:02}.png',dpi=100)
                self.plt.close(f)
        if violations:
            (self.output/'layout-violations.json').write_text(json.dumps(violations,indent=2)+'\n')
            raise ValueError(f'{len(violations)} layout violations; see layout-violations.json')
        return path
